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
    "- score：0~100 商机匹配分，按五档："
    "95~100=中移物联网/三大运营商直接采购主营品类（AI玩具终端/eSIM服务/通信模组/SIM卡）；"
    "85~94=其他甲方采购主营品类，或含公司技术能力点的可投标项目；"
    "70~84=下游终端项目（智能表计/车联网/安防/共享等，消耗公司的卡和模组）；"
    "50~69=相关但非核心（一般 IT/软硬件采购）；<50=无关或命中负面清单\n"
    "- matchLevel：score>=85 为「高」，70~84 为「中」，否则为「低」\n"
    "- tags：命中的业务标签（从主营关键词的业务线里选，字符串数组，例如 SIM卡/通信模组/AI玩具/eSIM物联服务/软件系统开发/智能表计/车联网）\n"
    "- commTech：涉及的通信制式（4G/5G/NB-IoT/Cat.1/Cat.4，多个用顿号分隔，没有则空字符串）\n"
    "- hasTraffic：是否涉及流量资费或连接管理（true/false）\n"
    "- hasAI：是否涉及 AI 或语音功能（true/false）\n"
    "- procurementCategory：采购品类，从以下选一个：AI玩具终端/eSIM物联服务/通信模组/SIM卡/软件系统/智能终端/其他\n"
    "- bidThreshold：业绩门槛要求（如「≥100万」「≥500万」，没有则空字符串）\n"
    "- needIso：是否要求 ISO 体系认证（true/false）\n"
    "- needPatent：是否要求专利或软件著作权（true/false）\n"
    "- allowJointVenture：是否接受联合体应答（true/false）\n"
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

        category = (result.get("procurementCategory") or "").strip()
        if category:
            out["procurementCategory"] = category
        threshold = (result.get("bidThreshold") or "").strip()
        if threshold:
            out["bidThreshold"] = threshold
        if isinstance(result.get("needIso"), bool):
            out["needIso"] = result["needIso"]
        if isinstance(result.get("needPatent"), bool):
            out["needPatent"] = result["needPatent"]
        if isinstance(result.get("allowJointVenture"), bool):
            out["allowJointVenture"] = result["allowJointVenture"]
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
    if score >= 85:
        return "高"
    if score >= 70:
        return "中"
    return "低"
