"""DeepSeek 大模型增强：对公告正文做摘要 + 关键词提取。

作为处理管线的一环（PROCESS_PIPELINE=processing.ai:DeepSeekEnrich），
在 save_notice 时对每条公告调用一次；失败不阻断采集，只回退为 pending。
"""
import json
import logging

import config

logger = logging.getLogger(__name__)

DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-chat"
MAX_CHARS = 6000  # 正文截断长度，控制成本

SYSTEM = (
    "你是一名招投标数据整理助手。阅读公告正文，输出 JSON，包含两个字段：\n"
    "summary：用 2~3 句话概括这条公告（采购方、项目内容、关键要求，如提到金额/时间也一并说明）。\n"
    "keywords：5~10 个业务关键词，用字符串数组表示。\n"
    "只输出 JSON，不要任何其它文字。"
)


def _chat(text):
    """调用 DeepSeek，返回解析后的 dict；失败抛异常。"""
    import requests

    key = (config.DEEPSEEK_API_KEY or "").strip()
    if not key:
        raise RuntimeError("未配置 DEEPSEEK_API_KEY")
    resp = requests.post(
        DEEPSEEK_URL,
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        json={
            "model": MODEL,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": text[:MAX_CHARS]},
            ],
            "temperature": 0.1,
            "max_tokens": 1200,
            "response_format": {"type": "json_object"},
        },
        timeout=60,
    )
    resp.raise_for_status()
    body = resp.json()
    content = body["choices"][0]["message"]["content"]
    return json.loads(content)


class DeepSeekEnrich:
    name = "deepseek_enrich"

    def on_notice(self, notice):
        text = (notice.get("detailText") or "").strip()
        if not text:
            return {"processStatus": "pending", "processNote": "无正文，跳过 AI 增强"}
        try:
            result = _chat(text)
        except Exception as exc:
            logger.warning("AI 增强失败：%s", str(exc)[:120])
            return {"processStatus": "pending", "processNote": "AI 增强失败：" + str(exc)[:120]}
        if not isinstance(result, dict):
            return {"processStatus": "pending", "processNote": "AI 返回格式异常"}
        summary = (result.get("summary") or "").strip()
        keywords = result.get("keywords") or []
        if isinstance(keywords, str):
            keywords = [k.strip() for k in keywords.replace("，", ",").split(",") if k.strip()]
        keywords = [str(k).strip() for k in keywords if str(k).strip()][:20]
        out = {
            "processStatus": "enriched",
            "processNote": "已由 DeepSeek 生成摘要与关键词",
        }
        if summary:
            out["summary"] = summary
        if keywords:
            out["keywords"] = keywords
        return out
