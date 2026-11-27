import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dealab.contract.extract import extract_text  # noqa: E402
from dealab.contract.llm import DEFAULT_MODEL, MAX_CHARS, MODELS, ReviewError, review_with_claude  # noqa: E402
from dealab.contract.report import to_docx_bytes  # noqa: E402
from dealab.contract.rules import review as rule_review  # noqa: E402
from dealab.contract.schema import RISK_LABEL, WI_TYPICAL_EXCLUSIONS  # noqa: E402

SAMPLE = (ROOT / "dealab" / "contract" / "samples" / "sample_spa_ko.txt").read_text(encoding="utf-8")
OWNER_MAX_CHARS = 60_000


def secret(name, default=None):
    try:
        return st.secrets.get(name, default)
    except Exception:
        return default


OWNER_KEY = secret("ANTHROPIC_API_KEY")
OWNER_LIMIT = int(secret("OWNER_KEY_SESSION_LIMIT", 3))
st.session_state.setdefault("owner_uses", 0)

st.title("⚖️ 투자계약 검토 (LLM PoC)")
st.caption("주식매매계약(SPA)·주주간계약을 매수인 관점에서 검토합니다. "
           "① 규칙 기반 1차 검토(즉시, 무료) → ② Claude 정밀 검토(구조화 출력) → Word 보고서")
st.warning("**실제 거래 문서나 기밀 자료를 올리지 마세요.** 업로드 파일은 저장하지 않지만, LLM 검토 시 내용이 Claude API로 전송됩니다. "
           "이 도구는 검토 보조 자료이며 법률 자문이 아닙니다.", icon="🔒")

with st.sidebar:
    st.header("LLM 설정")
    model = st.selectbox("모델", list(MODELS), format_func=lambda m: MODELS[m],
                         index=list(MODELS).index(DEFAULT_MODEL))
    user_key = st.text_input("내 Anthropic API 키 (선택)", type="password",
                             help="입력하면 본인 키로 호출합니다. 키는 이 세션 메모리에만 있고 저장되지 않습니다.")
    if user_key:
        st.success("본인 API 키로 검토합니다.")
    elif OWNER_KEY:
        left = max(0, OWNER_LIMIT - st.session_state["owner_uses"])
        st.info(f"데모 키 사용 가능: 이 세션에서 {left}회 남음 (문서당 {OWNER_MAX_CHARS:,}자 이하)")
    else:
        st.info("LLM 검토에는 API 키가 필요합니다. 키가 없어도 규칙 기반 검토와 샘플은 쓸 수 있습니다.")

# ------------------------------------------------------------------ 입력
src = st.radio("계약서", ["샘플 계약서 (가상 SPA)", "파일 업로드 (PDF·DOCX·TXT)", "텍스트 붙여넣기"], horizontal=True)
text = ""
if src.startswith("샘플"):
    text = SAMPLE
    st.caption("데모용으로 작성한 가상의 주식매매계약서입니다. 매수인에게 불리한 조항을 일부러 넣었습니다.")
elif src.startswith("파일"):
    up = st.file_uploader("계약서 파일", type=["pdf", "docx", "txt"])
    if up:
        try:
            text = extract_text(up.name, up.getvalue())
        except Exception as e:
            st.error(f"텍스트를 추출하지 못했습니다: {e}")
        if up and not text:
            st.error("텍스트가 없습니다. 스캔 이미지 PDF는 OCR 후 올려 주세요.")
else:
    text = st.text_area("계약서 본문", height=240, placeholder="계약서 텍스트를 붙여넣으세요")

if not text.strip():
    st.stop()

with st.expander(f"계약서 원문 보기 ({len(text):,}자)"):
    st.text(text[:20000] + ("\n…(이하 생략)" if len(text) > 20000 else ""))

doc_id = hashlib.sha256(text.encode()).hexdigest()[:16]
rules = rule_review(text)


# ------------------------------------------------------------------ 렌더링
def render(result, key):
    rc = result["risk_counts"]
    c = st.columns(4)
    for col, lvl in zip(c, ("high", "medium", "low", "none")):
        col.metric(RISK_LABEL[lvl], f"{rc.get(lvl, 0)}건")
    if result.get("overall_summary"):
        st.markdown(f"**종합 의견** — {result['overall_summary']}")
    if result.get("buyer_friendliness"):
        st.markdown(f"**매수인 우호도** {result['buyer_friendliness']} / 5  (1 = 매도인에 매우 유리, 5 = 매수인에 매우 유리)")
    a, b = st.columns(2)
    if result.get("top_risks"):
        a.markdown("**핵심 위험**\n" + "\n".join(f"- {x}" for x in result["top_risks"]))
    if result.get("negotiation_points"):
        b.markdown("**협상 포인트**\n" + "\n".join(f"- {x}" for x in result["negotiation_points"]))

    df = pd.DataFrame([{
        "위험도": RISK_LABEL.get(cl.get("risk_level", "none"), ""), "항목": cl.get("label", cl["category"]),
        "조항": cl.get("section_ref") or ("없음" if not cl.get("found") else ""), "검토 내용": cl.get("summary", ""),
    } for cl in result["clauses"]])
    rank = {"🔴 높음": 0, "🟠 중간": 1, "🟢 낮음": 2, "⚪ 정보": 3}
    df = df.sort_values("위험도", key=lambda s: s.map(rank), kind="stable")
    st.dataframe(df, hide_index=True, width="stretch")

    st.markdown("**조항별 상세 (높음·중간)**")
    for cl in sorted(result["clauses"], key=lambda x: rank.get(RISK_LABEL.get(x.get("risk_level", "none")), 9)):
        if cl.get("risk_level") not in ("high", "medium"):
            continue
        with st.expander(f"{RISK_LABEL[cl['risk_level']]} · {cl.get('label')} {('· ' + cl['section_ref']) if cl.get('section_ref') else ''}"):
            if cl.get("quote"):
                st.markdown(f"> {cl['quote']}")
            st.markdown(f"**검토** {cl.get('summary', '')}")
            if cl.get("risk_reason"):
                st.markdown(f"**이유** {cl['risk_reason']}")
            if cl.get("recommendation"):
                st.markdown(f"**협상 제안** {cl['recommendation']}")
    if result.get("missing_rw_topics"):
        st.markdown(f"**진술보장 누락 의심 주제** — {', '.join(result['missing_rw_topics'])}")
    wi = result.get("wi_insurance")
    if wi and (wi.get("summary") or wi.get("gaps")):
        st.markdown("**진술보장보험(W&I) 관점**")
        if wi.get("summary"):
            st.markdown(wi["summary"])
        for g in wi.get("gaps", []):
            st.markdown(f"- {g}")
    d1, d2, _ = st.columns([1, 1, 2])
    d1.download_button("📝 Word 보고서", to_docx_bytes(result), f"contract_review_{key}.docx",
                       "application/vnd.openxmlformats-officedocument.wordprocessingml.document", key=f"docx_{key}")
    d2.download_button("{ } JSON", json.dumps(result, ensure_ascii=False, indent=2, default=str),
                       f"contract_review_{key}.json", "application/json", key=f"json_{key}")


t1, t2, t3 = st.tabs(["① 규칙 기반 1차 검토", "② Claude 정밀 검토", "방법론"])

with t1:
    st.caption(f"키워드·숫자 추출 규칙으로 {rules['articles']}개 조항을 즉시 검토합니다. 문맥 해석에는 한계가 있으니 LLM 검토와 비교해 보세요.")
    render(rules, "rules")

with t2:
    cache = st.session_state.setdefault("llm_results", {})
    key_to_use = user_key or OWNER_KEY
    limit_chars = MAX_CHARS if user_key else OWNER_MAX_CHARS
    can_run = bool(key_to_use) and (user_key or st.session_state["owner_uses"] < OWNER_LIMIT)
    if len(text) > limit_chars:
        st.info(f"문서가 {limit_chars:,}자를 넘어 앞부분 {limit_chars:,}자만 검토합니다."
                + ("" if user_key else " 본인 API 키를 넣으면 더 긴 문서를 검토할 수 있습니다."))
    run = st.button("🤖 Claude로 정밀 검토", type="primary", disabled=not can_run)
    if not key_to_use:
        st.markdown("API 키가 없으면 [console.anthropic.com](https://console.anthropic.com)에서 발급해 왼쪽에 입력하세요.")
    elif not can_run:
        st.warning("이 세션의 데모 키 사용 횟수를 모두 썼습니다. 본인 API 키를 입력하면 계속 쓸 수 있습니다.")
    if run:
        with st.spinner("Claude가 계약서를 검토하는 중입니다… (보통 30초~1분)"):
            try:
                res = review_with_claude(text[:limit_chars], key_to_use, model=model, rules_result=rules)
                cache[(doc_id, model)] = res
                if not user_key:
                    st.session_state["owner_uses"] += 1
            except ReviewError as e:
                st.error(str(e))
    res = cache.get((doc_id, model))
    if res:
        m = res.get("meta", {})
        st.caption(f"모델 {m.get('model')} · 입력 {m.get('input_tokens') or '?'} / 출력 {m.get('output_tokens') or '?'} 토큰"
                   + (" · 문서 일부만 검토됨" if m.get("truncated") else ""))
        if m.get("stop_reason") == "max_tokens":
            st.warning("출력이 길이 제한에 걸려 일부 항목이 빠졌을 수 있습니다.")
        render(res, "llm")
        with st.expander("규칙 기반 vs LLM 위험도 비교"):
            rb = {c["category"]: c for c in rules["clauses"]}
            st.dataframe(pd.DataFrame([{
                "항목": c["label"], "규칙 기반": RISK_LABEL.get(rb[c["category"]]["risk_level"], ""),
                "LLM": RISK_LABEL.get(c.get("risk_level", "none"), ""),
                "일치": "✓" if rb[c["category"]]["risk_level"] == c.get("risk_level") else "",
            } for c in res["clauses"]]), hide_index=True, width="stretch")

with t3:
    st.markdown((ROOT / "docs" / "CONTRACT_REVIEW_GUIDE.md").read_text(encoding="utf-8"))
    st.markdown("**W&I 보험이 통상 보장하지 않는 항목 (검토 기준)**\n" + "\n".join(f"- {x}" for x in WI_TYPICAL_EXCLUSIONS))

st.divider()
st.caption("검토 보조 도구이며 법률 자문이 아닙니다. 최종 판단은 변호사 검토를 거치세요. · "
           "[GitHub 소스](https://github.com/BryanBYChoi/infra-deal-lab)")
