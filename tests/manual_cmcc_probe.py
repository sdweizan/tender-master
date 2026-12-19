# -*- coding: utf-8 -*-
"""
中国移动采购与招标网 (b2b.10086.cn) 采集测试 — 最终版
- 直连网站公开 JSON 接口（免登录 white_list_api），无需浏览器、无需 MongoDB
- 请求规范（从官网前端源码逆向还原）：
    POST /api-b2b/api-sync-es/white_list_api/b2b/publish/queryList
    payload = {name, publishType, publishOneType, purchaseType, companyType,
               size, current, creationDateStart, creationDateEnd, sfactApplColumn5:"PC"}
    POST /api-b2b/api-sync-es/white_list_api/b2b/publish/queryDetail
    payload = {publishId, publishUuid, publishType, sfactApplColumn5:"PC"}
    POST /api-b2b/api-file/file/listByAttrOnAuth
    payload = {attr1:"PT_VENDOR_PUBLISH", attr3:"PT_VENDOR_PUBLISH_FILE",
               attr2:<publishUuid>, authFlag:"N", sfactApplColumn5:"PC"}
"""
import json
import re
import sys
import time
from datetime import datetime

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import requests

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
BASE = "https://b2b.10086.cn/api-b2b"
LIST_URL = BASE + "/api-sync-es/white_list_api/b2b/publish/queryList"
DETAIL_URL = BASE + "/api-sync-es/white_list_api/b2b/publish/queryDetail"
FILE_URL = BASE + "/api-file/file/listByAttrOnAuth"
OUT_FILE = "cmcc_test_result.json"

# 子栏目代码（PROCUREMENT 大类下的 5 个 tab，顺序同官网）
PROCUREMENT_TABS = [
    ("PROCUREMENT", "采购公告"),
    ("PREQUALIFICATION", "资格预审公告"),
    ("CANDIDATE_PUBLICITY", "候选人公示"),
    ("SELECTION_RESULTS", "结果公示"),
    ("ONE_SOURCE_PROCUREMENT", "直接采购公告"),
]

CHANNELS = [
    ("tender", "招标采购公告", {"publishType": "PROCUREMENT"}),
    ("vendor", "供应商公告", {"publishType": "VENDOR"}),
    ("purchase_service", "采购服务公告", {"publishType": "PURCHASE_SERVICE"}),
    ("bidding_hall", "招标大厅·正在招标", {
        "publishType": "PROCUREMENT", "publishOneType": "PROCUREMENT", "homePageQueryType": "Bidding",
    }),
]


def make_session():
    session = requests.Session()
    session.headers.update({
        "User-Agent": UA,
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Origin": "https://b2b.10086.cn",
        "Referer": "https://b2b.10086.cn/",
        "Content-Type": "application/json",
        "processInstId": "-1",
        "userLoginName": "-1",
    })
    session.get("https://b2b.10086.cn/", timeout=20)
    return session


def strip_html(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()


def query_list(session, filters, size=10, current=1, days=None):
    payload = {
        "name": "",
        "publishType": filters["publishType"],
        "publishOneType": filters.get("publishOneType", ""),
        "purchaseType": "",
        "companyType": "",
        "size": size,
        "current": current,
        "creationDateStart": "",
        "creationDateEnd": "",
        "sfactApplColumn5": "PC",
    }
    if filters.get("homePageQueryType"):
        payload["homePageQueryType"] = filters["homePageQueryType"]
    if days:
        end = datetime.now().strftime("%Y-%m-%d")
        start = (datetime.now() - __import__("datetime").timedelta(days=days)).strftime("%Y-%m-%d")
        payload["creationDateStart"], payload["creationDateEnd"] = start, end
    resp = session.post(LIST_URL, json=payload, timeout=20)
    resp.raise_for_status()
    body = resp.json()
    if body.get("code") != 0:
        raise RuntimeError(body.get("msg") or "列表查询失败")
    data = body["data"] or {}
    return data.get("content") or [], data.get("totalElements")


def query_detail(session, row):
    resp = session.post(
        DETAIL_URL,
        json={
            "publishId": row["id"],
            "publishUuid": row["uuid"],
            "publishType": row["publishType"],
            "sfactApplColumn5": "PC",
        },
        timeout=20,
    )
    resp.raise_for_status()
    body = resp.json()
    if body.get("code") != 0:
        return {"error": body.get("msg")}
    data = body["data"] or {}
    content = data.get("noticeContent") or ""
    info = {
        "contentType": data.get("contentType") or "html",
        "tenantName": data.get("tenantName"),
    }
    if info["contentType"] == "pdf":
        # PDF 公告：noticeContent 是 base64，解出字节数并标明，不当正文输出
        import base64 as _base64
        try:
            pdf_bytes = _base64.b64decode(content)
            info.update({"contentIsPdf": True, "pdfBytes": len(pdf_bytes)})
        except Exception:
            info.update({"contentIsPdf": True, "pdfBytes": 0})
    else:
        info.update({
            "contentText": strip_html(content)[:2500],
            "contentLength": len(content),
        })
    return info


def query_files(session, row):
    resp = session.post(
        FILE_URL,
        json={
            "attr1": "PT_VENDOR_PUBLISH",
            "attr3": "PT_VENDOR_PUBLISH_FILE",
            "attr2": row["uuid"],
            "authFlag": "N",
            "sfactApplColumn5": "PC",
        },
        timeout=20,
    )
    resp.raise_for_status()
    body = resp.json()
    files = []
    for item in body.get("data") or []:
        files.append({
            "name": item.get("filename"),
            "sizeBytes": int(item.get("filesize") or 0),
            "fileType": item.get("fileType"),
        })
    return files


def normalize(row):
    return {
        "siteNoticeId": row.get("id"),
        "uuid": row.get("uuid"),
        "title": row.get("name"),
        "publishTime": row.get("publishDate"),
        "province": row.get("companyTypeName"),
        "publishType": row.get("publishType_dictText"),
        "noticeType": row.get("publishOneType_dictText"),
        "saleDeadline": row.get("tenderSaleDeadline"),
        "openTime": row.get("backDate"),
        "publicityEnd": row.get("publicityEndTime"),
        "detailUrl": (
            f"https://b2b.10086.cn/#/noticeDetail?publishId={row.get('id')}"
            f"&publishUuid={row.get('uuid')}&publishType={row.get('publishType')}"
        ),
    }


def main():
    print("=" * 80)
    print("中国移动采购与招标网 采集测试（直连 JSON 接口 / 无 MongoDB / 无浏览器）")
    print("=" * 80)
    session = make_session()
    result = {
        "source": "中国移动采购与招标网",
        "home": "https://b2b.10086.cn",
        "crawlTime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "method": "HTTP JSON API（免登录 white_list_api）",
        "subTypes": {code: label for code, label in PROCUREMENT_TABS},
        "channels": {},
        "errors": [],
    }

    for code, label, filters in CHANNELS:
        print(f"\n>>> 栏目 [{label}] {filters}")
        try:
            rows, total = query_list(session, filters, size=10, current=1)
            print(f"    站内总量 {total} 条，本页取 {len(rows)} 条")
            notices = []
            for index, row in enumerate(rows):
                notice = normalize(row)
                if index < 2:  # 每个栏目前 2 条演示详情 + 附件
                    try:
                        notice["detail"] = query_detail(session, row)
                        notice["attachments"] = query_files(session, row)
                        annex = notice["attachments"]
                        note = f"附件 {len(annex)} 个" if annex else "无附件"
                        if notice["detail"].get("contentIsPdf"):
                            note += f" | 正文为 PDF {notice['detail']['pdfBytes'] // 1024} KB"
                        else:
                            note += f" | 正文 {notice['detail'].get('contentLength', 0)} 字"
                        print(f"    [{index + 1}] {notice['title'][:44]} | {note}")
                    except Exception as exc:
                        notice["detailError"] = str(exc)[:150]
                        print(f"    [{index + 1}] {notice['title'][:44]} | 详情失败: {str(exc)[:60]}")
                    time.sleep(0.5)
                else:
                    print(f"    [{index + 1}] {notice['title'][:44]}")
                notices.append(notice)
            result["channels"][code] = {
                "label": label,
                "filters": filters,
                "totalInSite": total,
                "countThisPage": len(notices),
                "notices": notices,
            }
        except Exception as exc:
            msg = f"{label} 采集失败: {exc}"
            result["errors"].append(msg)
            print(f"    [错误] {msg}")

    with open(OUT_FILE, "w", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)

    total_rows = sum(ch.get("countThisPage", 0) for ch in result["channels"].values())
    print()
    print("=" * 80)
    print(f"完成：{len(result['channels'])} 个栏目 / {total_rows} 条标讯")
    print(f"JSON 已写入: {OUT_FILE}")
    print("=" * 80)


if __name__ == "__main__":
    main()
