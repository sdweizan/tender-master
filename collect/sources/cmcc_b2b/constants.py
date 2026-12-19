"""中国移动采购与招标网。地址、栏目和接口只在这里改。"""

SOURCE_ID = "cmcc_b2b"
SOURCE_NAME = "中国移动采购与招标网"
HOME_URL = "https://b2b.10086.cn"

# 官网前端统一走 /api-b2b 网关，接口在 white_list_api（免登录）下。
API_BASE = "https://b2b.10086.cn/api-b2b"
LIST_URL = API_BASE + "/api-sync-es/white_list_api/b2b/publish/queryList"
DETAIL_URL = API_BASE + "/api-sync-es/white_list_api/b2b/publish/queryDetail"
FILE_URL = API_BASE + "/api-file/file/listByAttrOnAuth"

# 每个请求都要带这个字段（官网前端写死的终端标识）。
SFACT_APPL_COLUMN5 = "PC"

# 分页：服务端单页最大 10 条。回看窗口用 creationDateStart/End。
PAGE_SIZE = 10

# 列表行字段（queryList 返回的 JSON 键）
ROW_FIELDS = {
    "id": "siteNoticeId",
    "uuid": "uuid",
    "name": "title",
    "publishDate": "publishTime",
    "companyTypeName": "province",
    "publishOneType": "noticeTypeCode",
    "publishOneType_dictText": "noticeType",
    "tenderSaleDeadline": "saleDeadline",
    "backDate": "openTime",
}

# 栏目 → 接口筛选参数。publishType 是大类，publishOneType 是子栏目。
# PROCUREMENT 大类子栏目：PROCUREMENT 采购公告 / PREQUALIFICATION 资格预审公告 /
# CANDIDATE_PUBLICITY 候选人公示 / SELECTION_RESULTS 结果公示 / ONE_SOURCE_PROCUREMENT 直接采购公告。
CHANNEL_FILTERS = {
    "tender": {"publishType": "PROCUREMENT"},
    "purchase": {"publishType": "PROCUREMENT", "publishOneType": "PROCUREMENT"},
    "prequal": {"publishType": "PROCUREMENT", "publishOneType": "PREQUALIFICATION"},
    "candidate": {"publishType": "PROCUREMENT", "publishOneType": "CANDIDATE_PUBLICITY"},
    "result": {"publishType": "PROCUREMENT", "publishOneType": "SELECTION_RESULTS"},
    "direct": {"publishType": "PROCUREMENT", "publishOneType": "ONE_SOURCE_PROCUREMENT"},
}

CHANNELS = (
    ("tender", "招标采购公告"),
    ("purchase", "采购公告"),
    ("prequal", "资格预审公告"),
    ("candidate", "候选人公示"),
    ("result", "结果公示"),
    ("direct", "直接采购公告"),
)

INTERVAL_MINUTES = 60
