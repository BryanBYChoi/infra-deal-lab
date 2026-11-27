"""계약 검토 항목(카테고리)과 LLM 출력 스키마 — 규칙 기반·LLM 검토가 같은 구조를 씁니다."""

CATEGORIES = [
    # key, 라벨, 설명(매수인 관점에서 보는 이유)
    ("rw_scope", "진술보장 범위", "재무·소송·법규·조세·환경·지식재산·노무 등 핵심 항목이 빠짐없이 들어 있는지"),
    ("knowledge", "지식한정 (알고 있는 한)", "매도인 인지 범위로 진술을 좁히면 모르는 위험은 매수인이 떠안음"),
    ("losses_def", "손해의 정의", "간접·특별손해, 일실이익 배제 범위"),
    ("cap", "손해배상 한도 (Cap)", "매매대금 대비 배상 총액 상한"),
    ("basket", "바스켓 · 최소청구금액", "건당 최소금액(de minimis)과 누적 기준(공제형/전액형)"),
    ("survival", "청구기간 (존속기간)", "일반 진술 12~24개월, 조세·기본 진술은 더 길게가 일반적"),
    ("specific_indemnity", "특별손해배상 (알려진 위험)", "실사에서 드러난 소송·조세 위험을 한도와 별도로 보전하는 조항"),
    ("sandbagging", "매수인 인지 사항 배제 (Anti-sandbagging)", "실사로 알았던 사항의 청구를 막는 조항"),
    ("exclusive_remedy", "유일한 구제수단", "계약상 손해배상 외 다른 청구 차단"),
    ("mac", "중대한 부정적 영향 (MAC)", "거래종결 전 위험 배분 — 정의와 예외 범위"),
    ("cp", "거래종결 선행조건", "인허가, 진술 정확성, 확약 이행 등"),
    ("financing", "인수금융 조건 (Financing out)", "자금조달 실패 시 매수인 보호 여부"),
    ("price_adj", "매매대금 조정", "순운전자본·순차입금 조정, 산정 주체와 이의 절차"),
    ("covenants", "확약 · 운영제한", "서명~종결 사이 대상회사 운영 제한"),
    ("termination", "해제 · 위약금", "해제 기한(long-stop date)과 위약금의 쌍방성"),
    ("non_compete", "경업금지", "매도인의 경쟁사업 금지 기간·지역"),
    ("wi", "진술보장보험 (W&I)", "보험 가입 여부와 매도인 책임과의 관계"),
    ("governing_law", "준거법 · 분쟁해결", "준거법, 재판/중재"),
]
CATEGORY_KEYS = [c[0] for c in CATEGORIES]
LABELS = {k: lab for k, lab, _ in CATEGORIES}

RW_TOPICS = [
    ("재무제표", ["재무제표", "financial statement"]),
    ("소송", ["소송", "litigation", "claim"]),
    ("법규 준수", ["법령을 준수", "준수하고", "compliance with law"]),
    ("조세", ["조세", "세금", "tax"]),
    ("환경", ["환경", "environment"]),
    ("지식재산", ["지식재산", "특허", "intellectual property"]),
    ("노무·근로", ["근로", "노동", "노무", "employ", "labor"]),
    ("중요 계약", ["중요한 계약", "중요계약", "material contract"]),
    ("개인정보", ["개인정보", "data protection", "privacy"]),
]

# W&I 보험에서 통상 보장하지 않는 항목 (계약 검토 시 매도인 책임으로 남겨야 할 후보)
WI_TYPICAL_EXCLUSIONS = [
    "매수인이 이미 알고 있던 위반사항 (known issues)",
    "환경오염",
    "제조물책임",
    "퇴직연금 과소적립",
    "장래 예측·전망에 관한 사항",
    "이전가격 등 특수관계자 거래 관련 조세",
]

RISK_LEVELS = ["high", "medium", "low", "none"]
RISK_LABEL = {"high": "🔴 높음", "medium": "🟠 중간", "low": "🟢 낮음", "none": "⚪ 정보"}

# ---- LLM 도구 스키마 (forced tool call로 구조화 출력) ----
REVIEW_TOOL = {
    "name": "record_contract_review",
    "description": "매수인 관점의 M&A 계약 검토 결과를 구조화해 기록한다.",
    "input_schema": {
        "type": "object",
        "properties": {
            "document_type": {"type": "string", "description": "예: 주식매매계약(SPA), 주주간계약(SHA), 투자계약"},
            "parties": {
                "type": "object",
                "properties": {
                    "seller": {"type": "string"}, "buyer": {"type": "string"}, "target": {"type": "string"},
                },
            },
            "purchase_price": {"type": "string", "description": "매매대금 원문 표기 (없으면 빈 문자열)"},
            "clauses": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "category": {"type": "string", "enum": CATEGORY_KEYS},
                        "found": {"type": "boolean"},
                        "section_ref": {"type": "string", "description": "예: 제9조 제3항"},
                        "quote": {"type": "string", "description": "근거 원문 발췌, 200자 이내. 없으면 빈 문자열"},
                        "summary": {"type": "string"},
                        "risk_level": {"type": "string", "enum": RISK_LEVELS},
                        "risk_reason": {"type": "string"},
                        "recommendation": {"type": "string", "description": "매수인 협상 제안"},
                    },
                    "required": ["category", "found", "summary", "risk_level", "risk_reason", "recommendation"],
                },
            },
            "missing_rw_topics": {"type": "array", "items": {"type": "string"}},
            "wi_insurance": {
                "type": "object",
                "properties": {
                    "mentioned": {"type": "boolean"},
                    "summary": {"type": "string"},
                    "gaps": {"type": "array", "items": {"type": "string"},
                             "description": "W&I가 통상 보장하지 않아 매도인 책임으로 남겨야 할 위험"},
                },
            },
            "top_risks": {"type": "array", "items": {"type": "string"}},
            "negotiation_points": {"type": "array", "items": {"type": "string"}},
            "buyer_friendliness": {"type": "integer", "minimum": 1, "maximum": 5,
                                   "description": "1 = 매도인에 매우 유리, 5 = 매수인에 매우 유리"},
            "overall_summary": {"type": "string"},
        },
        "required": ["document_type", "clauses", "top_risks", "negotiation_points",
                     "buyer_friendliness", "overall_summary"],
    },
}
