"""中国移动采购与招标网。直接调官网免登录 JSON 接口，不开浏览器。"""
import base64
import datetime
import logging
import random
import time

import requests

from collect.sources.cmcc_b2b.constants import (
    CHANNEL_FILTERS,
    DETAIL_URL,
    FILE_URL,
    LIST_URL,
    PAGE_SIZE,
    SFACT_APPL_COLUMN5,
)
from collect.sources.cmcc_b2b.source import SOURCE
from crawl.files import files_settled, store_files
from crawl.identity import content_id, skip_as_duplicate
from crawl.job import JobResult, channels_for
from crawl.progress import mark
from crawl.record import build_notice
from crawl.runtime import gap_plan
from crawl.text import html_to_text
from crawl.trace import file_note, notice_line
from crawl.window import judge_date, label_of, window_bounds

logger = logging.getLogger(SOURCE.script)

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


class CmccSpider:
    spec = SOURCE

    def __init__(self):
        self._done = 0
        self._rest_every = 0

    def run(self, job, store, profile):
        """和浏览器爬虫同一个任务接口，只是把浏览器换成了官网 JSON 接口。"""
        result = JobResult()
        logger.info("打开 %s，接口直连，范围 %s", self.spec.name, label_of(job.span))
        start, end = window_bounds(job.lookback_hours)
        session = self._open_session()
        for channel in channels_for(self.spec, job):
            channel_id, label = channel.code, channel.name
            try:
                note = self._crawl_channel(session, job, store, channel_id, label, result, start, end)
                result.channels.append(f"{label}:{note}")
            except Exception as exc:
                result.failed += 1
                result.error = str(exc)
                result.channels.append(f"{label}:失败")
                logger.exception("栏目失败 %s", label)
        session.close()
        result.note = "；".join(result.channels)
        if result.saved == 0 and result.error and result.failed:
            result.status = "failed"
        elif result.failed:
            result.status = "partial"
        return result

    def _open_session(self):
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
        session.get("https://b2b.10086.cn/", timeout=30)
        return session

    def _gap(self, job, kind):
        seconds, self._done, self._rest_every = gap_plan(
            job.pace, kind, self._done, self._rest_every
        )
        if seconds >= 8:
            logger.info("停 %.0f 秒，避开固定频率", seconds)
        time.sleep(seconds)

    def _crawl_channel(self, session, job, store, channel_id, label, result, start, end):
        logger.info("栏目 %s", label)
        filters = CHANNEL_FILTERS[channel_id]
        page_no = 0
        while True:
            page_no += 1
            if page_no > job.max_pages:
                mark(store, self.spec, channel_id, label, page_no, result, "到达单次页数上限")
                return "到达单次页数上限"
            if job.page_end and page_no > job.page_end:
                mark(store, self.spec, channel_id, label, page_no, result, "到达指定页")
                return "到达指定页"
            rows = self._query_list(session, filters, page_no)
            if not rows:
                mark(store, self.spec, channel_id, label, page_no, result, "这一页没有公告")
                return "这一页没有公告"
            mark(store, self.spec, channel_id, label, page_no, result, f"正在看第 {page_no} 页")
            stop = False
            for row in rows:
                date_text = (row.get("publishDate") or "")[:19]
                decision = judge_date(date_text, start, end)
                if decision == "stop":
                    stop = True
                    break
                if decision != "take":
                    continue
                title = " ".join((row.get("name") or "").split())
                if not title:
                    continue
                self._take_row(session, job, store, channel_id, label, title, date_text, row, result)
            if stop:
                mark(store, self.spec, channel_id, label, page_no, result, "日期已早于采集范围")
                return "日期已早于采集范围"
            self._gap(job, "page")

    def _query_list(self, session, filters, page_no):
        payload = {
            "name": "",
            "publishType": filters.get("publishType", ""),
            "publishOneType": filters.get("publishOneType", ""),
            "purchaseType": "",
            "companyType": "",
            "size": PAGE_SIZE,
            "current": page_no,
            "creationDateStart": "",
            "creationDateEnd": "",
            "sfactApplColumn5": SFACT_APPL_COLUMN5,
        }
        resp = session.post(LIST_URL, json=payload, timeout=30)
        resp.raise_for_status()
        body = resp.json()
        if body.get("code") != 0:
            raise RuntimeError(body.get("msg") or "列表查询失败")
        return (body.get("data") or {}).get("content") or []

    def _take_row(self, session, job, store, channel_id, label, title, date_text, row, result):
        fingerprint = content_id(title)
        if not fingerprint:
            return
        existing = store.find_notice(self.spec.id, fingerprint, date_text)
        if skip_as_duplicate(existing, fingerprint) and files_settled(existing):
            result.skipped += 1
            logger.info("%s", notice_line(label, "跳过", title, "附件已齐"))
            return
        try:
            detail = self._query_detail(session, row)
            pdf_item = None
            if detail.get("contentType") == "pdf" and detail.get("pdfBytes"):
                pdf_item = self._save_pdf(fingerprint, title, detail["pdfBytes"])
                extracted = self._pdf_text(detail["pdfBytes"])
                text = (extracted + "\n\n[正文来源：PDF 附件]") if extracted else "正文为 PDF 附件"
                detail_html = ""
            else:
                text = html_to_text(detail.get("contentHtml") or "")
                detail_html = detail.get("contentHtml") or ""
            files = self._query_files(session, row)
            doc = build_notice(
                crawler_id=self.spec.id,
                source=self.spec.source,
                title=title,
                url=(
                    "https://b2b.10086.cn/#/noticeDetail?publishId={id}"
                    "&publishUuid={uuid}&publishType={ptype}"
                ).format(id=row.get("id"), uuid=row.get("uuid"), ptype=row.get("publishType")),
                content_id=fingerprint,
                create_time=date_text,
                channel_id=channel_id,
                channel_label=label,
                node_id=job.node_id,
                detail_text=text,
                detail_html=detail_html,
                file_urls=[item.get("url") for item in files if item.get("url")],
                site_notice_id=str(row.get("id") or ""),
                industry_hint="通信IT",
                extra={"tenantName": detail.get("tenantName") or ""},
            )
            doc["files"] = store_files(self.spec.net, self.spec.id, fingerprint, doc["fileUrl"])
            if pdf_item:
                doc["files"] = [pdf_item] + (doc["files"] or [])
            doc["script"] = self.spec.script
            outcome = store.save_notice(self.spec.id, doc)
            if outcome == "duplicate":
                result.skipped += 1
                step = "跳过"
            else:
                result.saved += 1
                step = "已保存"
            logger.info("%s", notice_line(label, step, title, file_note(doc["files"])))
        except Exception as exc:
            result.failed += 1
            logger.warning("%s", notice_line(label, "失败", title, str(exc)[:120]))
        self._gap(job, "detail")

    def _query_detail(self, session, row):
        resp = session.post(
            DETAIL_URL,
            json={
                "publishId": row.get("id"),
                "publishUuid": row.get("uuid"),
                "publishType": row.get("publishType"),
                "sfactApplColumn5": SFACT_APPL_COLUMN5,
            },
            timeout=30,
        )
        resp.raise_for_status()
        body = resp.json()
        if body.get("code") != 0:
            return {"contentHtml": "", "tenantName": "", "contentType": "html", "error": body.get("msg")}
        data = body.get("data") or {}
        content_type = (data.get("contentType") or "html").lower()
        result = {
            "contentType": content_type,
            "tenantName": data.get("tenantName") or "",
        }
        if content_type == "pdf":
            # PDF 公告：noticeContent 是 base64 编码的 PDF 字节，解码成附件，不当正文。
            result["contentHtml"] = ""
            try:
                result["pdfBytes"] = base64.b64decode(data.get("noticeContent") or "")
            except Exception:
                result["pdfBytes"] = b""
        else:
            result["contentHtml"] = data.get("noticeContent") or ""
            result["pdfBytes"] = b""
        return result

    def _query_files(self, session, row):
        resp = session.post(
            FILE_URL,
            json={
                "attr1": "PT_VENDOR_PUBLISH",
                "attr3": "PT_VENDOR_PUBLISH_FILE",
                "attr2": row.get("uuid"),
                "authFlag": "N",
                "sfactApplColumn5": SFACT_APPL_COLUMN5,
            },
            timeout=30,
        )
        resp.raise_for_status()
        body = resp.json()
        files = []
        for item in body.get("data") or []:
            files.append({
                "name": item.get("filename") or "",
                "url": (item.get("attr6") or "").strip(),
                "size": int(item.get("filesize") or 0),
            })
        return files

    def _save_pdf(self, fingerprint, title, pdf_bytes):
        """把 PDF 正文解码后的字节落盘成附件，返回附件条目。"""
        from crawl.files import FILES, _part, _safe_name, _unique, _relative, file_key
        folder = FILES / _part(self.spec.net) / _part(self.spec.id) / _part(fingerprint)
        folder.mkdir(parents=True, exist_ok=True)
        name = (_safe_name(title)[:50] or "正文") + ".pdf"
        target = _unique(folder, name)
        target.write_bytes(pdf_bytes)
        return {
            "key": file_key("pdf://" + fingerprint),
            "name": target.name,
            "url": "pdf://" + fingerprint,
            "path": _relative(target),
            "size": len(pdf_bytes),
            "ok": True,
            "error": "",
        }

    def _pdf_text(self, pdf_bytes):
        """从 PDF 字节里抽出文字正文。抽不出来就返回空串。"""
        import io
        try:
            import pdfplumber
        except ImportError:
            return ""
        try:
            with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
                parts = [page.extract_text() or "" for page in pdf.pages]
            return "\n".join(part for part in parts if part).strip()
        except Exception:
            return ""
