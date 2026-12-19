"""DeepSeek 大模型增强：正文摘要 + 关键词 + 商机匹配度打分 + 定制字段。

作为处理管线的一环（PROCESS_PIPELINE=processing.ai:DeepSeekEnrich），
在 save_notice 时对每条公告调用一次；失败不阻断采集，只回退为 pending。
业务画像（主营关键词/负面清单）见 processing/business.py。
"""
import json
import logging

import config

logger = logging.getLogger(__name__)

DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-chat"
MAX_CHARS = 6000  # 正文截断长度，控制成本

SYSTEM = (
    "你是一名物联网行业招投标商机分析助手。阅读公告正文，判断它与公司的业务匹配度。\n\n"
    "{profile}\n\n"
    "主营关键词（命中越多越相关）：{product_keywords}\n"
    "负面清单（命中说明无关）：{negative_keywords}\n\n"
    "输出 JSON，字段：\n"
    "- summary：2~3 句话概括（采购方、内容、关键要求、金额/时间如提到）\n"
    "- keywords：5~10 个业务关键词（字符串数组）\n"
    "- score：0~100 的商机匹配分。直接采购 SIM卡/通信模组/AI玩具/语音模组/软件系统开发 = 90~100；"
    "终端项目大量消耗物联网卡或模组（智能表计/车联网/共享/安防等）= 60~89；弱相关或命中负面清单 <60\n"
    "- matchLevel：score>=80 为「高」，60~79 为「中」，否则为「低」\n"
    "- tags：命中的业务标签（从主营关键词的业务线里选，字符串数组，例如 SIM卡/通信模组/AI玩具/软件系统开发/智能表计/车联网）\n"
    "- commTech：涉及的通信制式（4G/5G/NB-IoT/Cat.1/Cat.4，多个用顿号分隔，没有则空字符串）\n"
    "- hasTraffic：是否涉及流量资费或连接管理（true/false）\n"
    "- hasAI：是否涉及 AI 或语音功能（true/false）\n"
    "只输出 JSON，不要任何其它文字。"
)


def _chat(text):
    """调用 DeepSeek，返回解析后的 dict；失败抛异常。"""
    import requests
    from processing.business import (
        COMPANY_PROFILE,
        NEGATIVE_KEYWORDS,
        PRODUCT_KEYWORDS,
    )

    key = (config.DEEPSEEK_API_KEY or "").strip()
    if not key:
        raise RuntimeError("未配置 DEEPSEEK_API_KEY")
    system = SYSTEM.format(
        profile=COMPANY_PROFILE,
        product_keywords=json.dumps(PRODUCT_KEYWORDS, ensure_ascii=False),
        negative_keywords=json.dumps(NEGATIVE_KEYWORDS, ensure_ascii=False),
    )
    resp = requests.post(
        DEEPSEEK_URL,
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
        json={
            "model": MODEL,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": text[:MAX_CHARS]},
            ],
            "temperature": 0.1,
            "max_tokens": 1600,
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

        out = {
            "processStatus": "enriched",
            "processNote": "已由 DeepSeek 生成摘要、关键词与商机匹配分",
        }
        summary = (result.get("summary") or "").strip()
        if summary:
            out["summary"] = summary

        keywords = _as_list(result.get("keywords"))
        if keywords:
            out["keywords"] = keywords[:20]

        score = _as_int(result.get("score"))
        if score is not None:
            out["score"] = min(100, max(0, score))
            out["matchLevel"] = _match_level(out["score"])

        tags = _as_list(result.get("tags"))
        if tags:
            out["tags"] = tags[:20]

        comm_tech = (result.get("commTech") or "").strip()
        if comm_tech:
            out["commTech"] = comm_tech
        if isinstance(result.get("hasTraffic"), bool):
            out["hasTraffic"] = result["hasTraffic"]
        if isinstance(result.get("hasAI"), bool):
            out["hasAI"] = result["hasAI"]
        return out


def _as_list(value):
    if isinstance(value, list):
        items = [str(v).strip() for v in value if str(v).strip()]
    elif isinstance(value, str):
        items = [v.strip() for v in value.replace("，", ",").split(",") if v.strip()]
    else:
        return []
    return items


def _as_int(value):
    if value is None:
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


def _match_level(score):
    if score >= 80:
        return "高"
    if score >= 60:
        return "中"
    return "低"
