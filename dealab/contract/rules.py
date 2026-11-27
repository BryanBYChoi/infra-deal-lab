"""규칙 기반 1차 계약 검토 — API 없이 즉시 동작하는 기준선(baseline).

조항 위치 찾기(키워드) → 숫자 추출(한도 %, 청구기간, 최소청구금액) → 매수인 관점 위험 표시.
LLM 검토와 같은 출력 구조를 써서 두 결과를 나란히 비교할 수 있습니다.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

from .schema import CATEGORIES, LABELS, RW_TOPICS

KEYWORDS: Dict[str, List[str]] = {
    "rw_scope": ["진술 및 보장", "진술하고 보장", "represents and warrants", "representations and warranties"],
    "knowledge": ["알고 있는 한", "인지하는 한", "아는 한", "to the knowledge", "to the best of"],
    "losses_def": ['"손해"란', "“손해”란", "간접손해", "consequential", "\"losses\" means"],
    "cap": ["한도로 한다", "한도로", "상한으로", "상한액", "liability cap", "aggregate liability"],
    "basket": ["미만인 손해", "초과하는 경우 그 초과분", "초과분에 한하여", "바스켓", "basket", "de minimis", "deductible"],
    "survival": ["이내에 서면으로 청구", "존속", "survive", "survival"],
    "specific_indemnity": ["특별손해배상", "특정 손해", "특정손해", "specific indemnit"],
    "sandbagging": ["알았거나 알 수 있었", "알고 있었던 사항", "knew or should have known", "anti-sandbagging"],
    "exclusive_remedy": ["유일하고 배타적", "유일한 구제", "sole and exclusive"],
    "mac": ["중대한 부정적 영향", "중대한 부정적인 영향", "material adverse"],
    "cp": ["선행조건", "conditions precedent", "conditions to closing"],
    "financing": ["인수자금", "자금 조달", "자금조달", "financing"],
    "price_adj": ["매매대금의 조정", "순운전자본", "순차입금", "locked box", "completion accounts", "purchase price adjustment"],
    "covenants": ["확약", "통상적인 방법", "ordinary course", "covenant"],
    "termination": ["해제할 수 있다", "위약금", "terminate", "termination fee", "break fee"],
    "non_compete": ["경쟁하는 사업", "경업", "non-compet"],
    "wi": ["진술보장보험", "W&I", "warranty and indemnity insurance", "r&w insurance"],
    "governing_law": ["법에 따라 해석", "준거법", "중재", "governing law", "arbitration"],
}

ARTICLE_RE = re.compile(r"^\s*((?:제\s*\d+\s*조[^\n]*)|(?:Article\s+\d+[^\n]*)|(?:Section\s+\d+[^\n]*)|(?:별지[^\n]*))",
                        re.MULTILINE | re.IGNORECASE)


def split_articles(text: str) -> List[Dict[str, str]]:
    """조항 단위로 분할. 조항 표기가 없으면 문단 단위."""
    marks = list(ARTICLE_RE.finditer(text))
    if not marks:
        paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        return [{"ref": f"문단 {i + 1}", "title": p[:30], "body": p} for i, p in enumerate(paras)]
    out = []
    if marks[0].start() > 0:
        out.append({"ref": "전문", "title": "전문", "body": text[:marks[0].start()]})
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        heading = m.group(1).strip()
        ref = re.match(r"(제\s*\d+\s*조|Article\s+\d+|Section\s+\d+|별지\s*\d*)", heading, re.IGNORECASE)
        out.append({"ref": ref.group(1).replace(" ", "") if ref else heading[:10],
                    "title": heading, "body": text[m.start():end]})
    return out


def _sentences(body: str) -> List[str]:
    parts = re.split(r"(?<=[.。])\s+|\n", body)
    return [p.strip() for p in parts if p.strip()]


def _find(articles, keys) -> Optional[Dict[str, str]]:
    """1차: 조항 제목에서, 2차: 본문에서 — 키워드 우선순위 순서로 검색."""
    def hit(a, k):
        for s in _sentences(a["body"]):
            if k.lower() in s.lower():
                return {"ref": a["ref"], "quote": s[:200], "article": a}
        return {"ref": a["ref"], "quote": a["body"][:200], "article": a}
    for k in keys:
        for a in articles:
            if k.lower() in a["title"].lower():
                return hit(a, k)
    for k in keys:
        for a in articles:
            if k.lower() in a["body"].lower():
                return hit(a, k)
    return None


def _find_rw(articles) -> Optional[Dict[str, str]]:
    """매도인 진술보장 조항 우선."""
    for a in articles:
        t = a["title"]
        if ("진술" in t and "매도인" in t) or re.search(r"representations.*seller|seller.*representations", t, re.I):
            return {"ref": a["ref"], "quote": _sentences(a["body"])[1][:200] if len(_sentences(a["body"])) > 1 else a["title"],
                    "article": a}
    return _find(articles, KEYWORDS["rw_scope"])


def _pct_in_sentence(text: str, anchors: List[str]) -> Optional[float]:
    for s in _sentences(text):
        if any(a.lower() in s.lower() for a in anchors):
            p = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|퍼센트|percent)", s)
            if p:
                return float(p.group(1))
    return None


def _pct_near(text: str, anchors: List[str]) -> Optional[float]:
    for a in anchors:
        for m in re.finditer(re.escape(a), text, re.IGNORECASE):
            window = text[max(0, m.start() - 80): m.end() + 40]
            p = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|퍼센트|percent)", window)
            if p:
                return float(p.group(1))
    return None


def _months(text: str) -> Optional[float]:
    m = re.search(r"(\d+)\s*(개월|months?)", text, re.IGNORECASE)
    if m:
        return float(m.group(1))
    y = re.search(r"(\d+)\s*(년간|년 이내|years?)", text, re.IGNORECASE)
    return float(y.group(1)) * 12 if y else None


def _clause(cat, found, ref="", quote="", summary="", risk="none", reason="", rec="", **extracted):
    return dict(category=cat, label=LABELS[cat], found=found, section_ref=ref, quote=quote, summary=summary,
                risk_level=risk, risk_reason=reason, recommendation=rec, extracted=extracted)


def review(text: str) -> Dict:
    arts = split_articles(text)
    hits = {k: _find(arts, v) for k, v in KEYWORDS.items()}
    hits["rw_scope"] = _find_rw(arts)
    clauses: List[Dict] = []
    disclosed_litigation = bool(re.search(r"별지[^\n]*\n?[^\n]*소송|계류 중인 소송|pending litigation", text))

    # 진술보장 범위 & 누락 주제
    rw_text = hits["rw_scope"]["article"]["body"] if hits["rw_scope"] else ""
    missing = [name for name, kws in RW_TOPICS if not any(k.lower() in rw_text.lower() for k in kws)]
    h = hits["rw_scope"]
    if h:
        risk = "high" if {"환경", "지식재산"} & set(missing) else ("medium" if missing else "low")
        clauses.append(_clause("rw_scope", True, h["ref"], h["quote"],
                               f"진술보장 조항 발견. 누락 의심 주제: {', '.join(missing) or '없음'}", risk,
                               "핵심 주제가 빠지면 해당 위험은 손해배상 청구 대상이 되지 않습니다." if missing else "",
                               f"누락 주제({', '.join(missing)})의 진술보장 추가 요구" if missing else "",
                               missing_topics=missing))
    else:
        clauses.append(_clause("rw_scope", False, risk="high", reason="진술보장 조항을 찾지 못했습니다.",
                               rec="진술보장 조항 존재 여부를 원문에서 직접 확인"))

    h = hits["knowledge"]
    clauses.append(_clause("knowledge", bool(h), h["ref"] if h else "", h["quote"] if h else "",
                           "지식한정 문구가 있습니다." if h else "지식한정 문구를 찾지 못했습니다.",
                           "medium" if h else "low",
                           "매도인이 몰랐다고 주장하면 위반이 성립하지 않아 매수인 보호가 약해집니다." if h else "",
                           "재무제표·소송 등 핵심 진술에서 지식한정 삭제 또는 '합리적 조사 후 알 수 있었던' 기준으로 확대" if h else ""))

    h = hits["losses_def"]
    excl = bool(h and re.search(r"간접|특별손해|일실이익|consequential|lost profit", h["article"]["body"], re.I))
    clauses.append(_clause("losses_def", bool(h), h["ref"] if h else "", h["quote"] if h else "",
                           "손해 정의에서 간접·특별손해·일실이익을 배제합니다." if excl else ("손해 정의 조항 발견" if h else "손해 정의를 찾지 못했습니다."),
                           "medium" if excl else "low",
                           "가치평가가 이익 배수 기반이면 일실이익 배제로 실제 손실보다 적게 보전될 수 있습니다." if excl else "",
                           "배수(multiple) 기반 손해 산정 허용 또는 일실이익 배제 범위 축소" if excl else ""))

    h = hits["cap"]
    cap = _pct_in_sentence(text, ["한도로", "상한으로", "상한액", "liability cap", "aggregate liability"])
    if h:
        risk = "high" if cap is not None and cap < 10 else ("medium" if cap is None or cap < 20 else "low")
        clauses.append(_clause("cap", True, h["ref"], h["quote"],
                               f"손해배상 한도: 매매대금의 {cap:g}%" if cap is not None else "한도 조항 발견 (비율 추출 실패)",
                               risk, "국내 M&A에서 일반 진술 한도는 대체로 매매대금의 10~30% 수준에서 협상됩니다." if risk != "low" else "",
                               "일반 진술 한도 상향(예: 10~20%), 기본 진술(소유권·권한)·조세는 매매대금 전액 한도로 분리"
                               if risk != "low" else "", cap_pct=cap))
    else:
        clauses.append(_clause("cap", False, risk="medium", reason="한도 조항을 찾지 못했습니다.", rec="한도 존재 여부 확인"))

    h = hits["basket"]
    basket = _pct_in_sentence(text, ["초과하는 경우", "초과분", "basket", "deductible"])
    dmin = re.search(r"개별[^\n.]{0,20}?(\d+(?:,\d{3})*)\s*(억원|만원|원)\s*미만", text)
    deductible = bool(re.search(r"초과분에 한하여|deductible|excess only", text, re.I))
    if h:
        clauses.append(_clause("basket", True, h["ref"], h["quote"],
                               "바스켓 {}{}{}".format(f"매매대금의 {basket:g}%" if basket is not None else "",
                                                     " (공제형 — 초과분만 배상)" if deductible else " (전액형)",
                                                     f", 건당 최소 {dmin.group(1)}{dmin.group(2)}" if dmin else ""),
                               "medium" if deductible or (basket or 0) >= 1 else "low",
                               "공제형 바스켓은 기준금액까지의 손해를 매수인이 부담합니다." if deductible else "",
                               "공제형 → 전액형(tipping) 전환, 바스켓 비율 하향(예: 0.5%)" if deductible else "",
                               basket_pct=basket, de_minimis=(dmin.group(0) if dmin else None)))
    else:
        clauses.append(_clause("basket", False, summary="바스켓·최소청구금액을 찾지 못했습니다."))

    h = hits["survival"]
    months = _months(h["quote"]) if h else None
    if h:
        risk = "high" if months is not None and months < 12 else ("medium" if months is None or months < 18 else "low")
        clauses.append(_clause("survival", True, h["ref"], h["quote"],
                               f"청구기간 {months:g}개월" if months else "청구기간 조항 발견",
                               risk, "결산·감사를 한 번 거치기 전에 청구기간이 끝나면 재무 진술 위반을 발견하기 어렵습니다." if risk != "low" else "",
                               "일반 진술 18~24개월, 조세는 부과제척기간 + 60일, 기본 진술은 장기로 분리" if risk != "low" else "",
                               survival_months=months))
    else:
        clauses.append(_clause("survival", False, risk="medium", reason="청구기간을 찾지 못했습니다(법정 기간 적용 여부 확인).",
                               rec="청구기간 명시"))

    h = hits["specific_indemnity"]
    if h:
        clauses.append(_clause("specific_indemnity", True, h["ref"], h["quote"], "특별손해배상 조항이 있습니다.", "low"))
    else:
        clauses.append(_clause("specific_indemnity", False, summary="특별손해배상 조항이 없습니다.",
                               risk="high" if disclosed_litigation else "medium",
                               reason=("공개된 계류 소송이 있으나 별도 보전 장치가 없습니다. 공개 사항은 진술보장 위반이 아니고, "
                                       "인지 사항 배제 조항과 겹치면 청구가 사실상 불가능합니다.") if disclosed_litigation else
                               "실사에서 드러난 위험을 한도·바스켓과 별도로 보전할 장치가 없습니다.",
                               rec="공개 소송·조세 위험에 대해 한도·바스켓 미적용 특별손해배상 또는 에스크로/가격 차감 요구"))

    h = hits["sandbagging"]
    clauses.append(_clause("sandbagging", bool(h), h["ref"] if h else "", h["quote"] if h else "",
                           "매수인이 알았거나 알 수 있었던 사항의 청구를 배제합니다." if h else "인지 사항 배제 조항을 찾지 못했습니다.",
                           "high" if h else "low",
                           "'알 수 있었던'까지 포함하면 실사 자료에 있던 모든 사항이 청구 대상에서 빠질 수 있습니다." if h else "",
                           "조항 삭제(pro-sandbagging) 또는 '실제로 알았던' 사항으로 축소" if h else ""))

    h = hits["exclusive_remedy"]
    clauses.append(_clause("exclusive_remedy", bool(h), h["ref"] if h else "", h["quote"] if h else "",
                           "계약상 손해배상이 유일한 구제수단입니다." if h else "유일 구제수단 조항을 찾지 못했습니다.",
                           "medium" if h else "none",
                           "한도가 낮은 상태에서 다른 청구(불법행위 등)도 막힙니다." if h else "",
                           "사기·고의 은폐는 예외로 명시" if h else ""))

    h = hits["mac"]
    thr = _pct_in_sentence(h["article"]["body"], ["초과"]) if h else None
    clauses.append(_clause("mac", bool(h), h["ref"] if h else "", h["quote"] if h else "",
                           (f"MAC 정의에 정량 기준(매매대금의 {thr:g}%)과 예외 조항이 있습니다." if thr else "MAC 정의 조항 발견") if h
                           else "MAC 조항을 찾지 못했습니다.",
                           "medium",
                           "기준이 높고 예외가 넓으면 서명~종결 사이 악재가 생겨도 거래를 멈출 수 없습니다." if h
                           else "거래종결 전 중대한 악재에 대한 보호 장치가 없습니다.",
                           "정량 기준 하향, 예외 사유에 '대상회사에 불균형적 영향' 단서 추가" if h else "MAC 부존재를 선행조건에 추가",
                           threshold_pct=thr))

    h = hits["cp"]
    clauses.append(_clause("cp", bool(h), h["ref"] if h else "", h["quote"] if h else "",
                           "거래종결 선행조건이 있습니다." if h else "선행조건을 찾지 못했습니다.",
                           "low" if h else "medium"))

    h = hits["financing"]
    no_out = bool(h and re.search(r"관계없이|regardless", h["quote"]))
    clauses.append(_clause("financing", bool(h), h["ref"] if h else "", h["quote"] if h else "",
                           "인수자금 조달과 무관하게 종결 의무를 부담합니다 (financing out 없음)." if no_out
                           else ("자금조달 관련 문구 발견" if h else "자금조달 조건을 찾지 못했습니다."),
                           "high" if no_out else "low",
                           "인수금융이 무산돼도 종결 의무가 남고, 위약금 조항과 결합하면 손실이 확정됩니다." if no_out else "",
                           "인수금융 확약서(commitment) 확보 전 서명 지양, 역위약금 상한·단독 구제수단화 협상" if no_out else ""))

    h = hits["price_adj"]
    seller_prep = bool(h and re.search(r"매도인이 작성", h["article"]["body"]))
    days = re.search(r"(\d+)\s*영업일 이내에 서면으로 이의", h["article"]["body"]) if h else None
    clauses.append(_clause("price_adj", bool(h), h["ref"] if h else "", h["quote"] if h else "",
                           "순운전자본 기준 가격조정이 있습니다." + (" 매도인이 산정합니다." if seller_prep else "") if h
                           else "가격조정 조항을 찾지 못했습니다 (locked box 여부 확인).",
                           "medium" if seller_prep else "low",
                           (f"매도인이 산정하고 이의 기간이 {days.group(1)}영업일로 짧습니다." if days else "매도인이 산정합니다.") if seller_prep else "",
                           "종결 재무제표는 매수인(대상회사 경영진)이 작성, 이의 기간 30~60일, 독립 회계법인 판단 절차 추가" if seller_prep else ""))

    h = hits["covenants"]
    clauses.append(_clause("covenants", bool(h), h["ref"] if h else "", h["quote"] if h else "",
                           "서명~종결 사이 운영 제한 확약이 있습니다." if h else "확약 조항을 찾지 못했습니다.",
                           "low" if h else "medium"))

    h = hits["termination"]
    buyer_fee = bool(h and re.search(r"매수인은 매도인에게[^\n]*위약금", text))
    seller_fee = bool(re.search(r"매도인은 매수인에게[^\n]*위약금", text))
    clauses.append(_clause("termination", bool(h), h["ref"] if h else "", h["quote"] if h else "",
                           ("매수인만 위약금을 부담합니다." if buyer_fee and not seller_fee else "해제 조항 발견") if h
                           else "해제 조항을 찾지 못했습니다.",
                           "medium" if buyer_fee and not seller_fee else "low",
                           "위약금이 일방적이면 매도인 귀책 무산 시 매수인 손실(실사·자문비용)이 보전되지 않습니다." if buyer_fee and not seller_fee else "",
                           "쌍방 위약금 또는 매도인 귀책 시 비용 보전 조항 추가" if buyer_fee and not seller_fee else ""))

    h = hits["non_compete"]
    nc = _months(h["quote"]) if h else None
    clauses.append(_clause("non_compete", bool(h), h["ref"] if h else "", h["quote"] if h else "",
                           f"경업금지 {nc / 12:g}년" if nc else ("경업금지 조항 발견" if h else "경업금지 조항을 찾지 못했습니다."),
                           "low" if h else "medium", "" if h else "매도인이 인수 직후 경쟁사업을 할 수 있습니다.",
                           "" if h else "경업·임직원 유인금지 2~3년 추가"))

    h = hits["wi"]
    clauses.append(_clause("wi", bool(h), h["ref"] if h else "", h["quote"] if h else "",
                           "W&I 보험 관련 조항이 있습니다." if h else "W&I 보험 언급이 없습니다.", "none",
                           "", "매도인 한도가 낮다면 W&I로 보완하되, 보험이 보장하지 않는 항목(인지 사항·환경·제조물책임 등)은 특별손해배상으로 매도인에게 남겨야 합니다."))

    h = hits["governing_law"]
    clauses.append(_clause("governing_law", bool(h), h["ref"] if h else "", h["quote"] if h else "",
                           "준거법·분쟁해결 조항이 있습니다." if h else "준거법 조항을 찾지 못했습니다.", "low" if h else "medium"))

    order = {k: i for i, (k, _, _) in enumerate(CATEGORIES)}
    clauses.sort(key=lambda c: order[c["category"]])
    counts = {lvl: sum(1 for c in clauses if c["risk_level"] == lvl) for lvl in ("high", "medium", "low", "none")}
    return {"engine": "rules", "articles": len(arts), "clauses": clauses, "missing_rw_topics": missing,
            "disclosed_litigation": disclosed_litigation, "risk_counts": counts}
