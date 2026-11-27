import io
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dealab.contract.extract import extract_text  # noqa: E402
from dealab.contract.llm import ReviewError, build_messages, normalize, review_with_claude  # noqa: E402
from dealab.contract.report import build_report  # noqa: E402
from dealab.contract.rules import review, split_articles  # noqa: E402
from dealab.contract.schema import CATEGORY_KEYS  # noqa: E402

SAMPLE = (ROOT / "dealab" / "contract" / "samples" / "sample_spa_ko.txt").read_text(encoding="utf-8")


def by_cat(result):
    return {c["category"]: c for c in result["clauses"]}


def test_split_articles_finds_all_articles():
    arts = split_articles(SAMPLE)
    refs = [a["ref"] for a in arts]
    assert "제1조" in refs and "제12조" in refs and any(r.startswith("별지") for r in refs)


def test_rules_extract_numbers_and_flags_on_sample():
    r = review(SAMPLE)
    c = by_cat(r)
    assert len(r["clauses"]) == len(CATEGORY_KEYS)
    assert c["cap"]["extracted"]["cap_pct"] == 5 and c["cap"]["risk_level"] == "high"
    assert c["cap"]["section_ref"] == "제9조"
    assert c["survival"]["extracted"]["survival_months"] == 12
    assert c["basket"]["extracted"]["basket_pct"] == 1
    assert c["knowledge"]["found"] and c["sandbagging"]["risk_level"] == "high"
    assert c["financing"]["risk_level"] == "high"
    assert not c["specific_indemnity"]["found"] and c["specific_indemnity"]["risk_level"] == "high"
    assert c["mac"]["extracted"]["threshold_pct"] == 30
    assert c["rw_scope"]["section_ref"] == "제6조"
    assert "환경" in r["missing_rw_topics"] and "재무제표" not in r["missing_rw_topics"]
    assert c["covenants"]["section_ref"] == "제8조"


def test_rules_on_buyer_friendly_text():
    text = ("제1조 (손해배상)\n매도인의 배상책임은 매매대금의 25%를 한도로 한다. 매수인은 거래종결일로부터 24개월 이내에 서면으로 청구할 수 있다.\n"
            "제2조 (특별손해배상)\n매도인은 별지 소송으로 인한 손해를 한도와 관계없이 특별손해배상한다.")
    c = by_cat(review(text))
    assert c["cap"]["risk_level"] == "low" and c["survival"]["risk_level"] == "low"
    assert c["specific_indemnity"]["found"]


class FakeClient:
    def __init__(self, blocks, usage=(100, 50), stop="tool_use"):
        self.kw = None
        outer = self

        class M:
            def create(self, **kw):
                outer.kw = kw
                return NS(content=blocks, usage=NS(input_tokens=usage[0], output_tokens=usage[1]), stop_reason=stop)
        self.messages = M()


def tool_block(payload):
    return NS(type="tool_use", name="record_contract_review", input=payload)


def test_llm_forced_tool_call_and_normalization():
    payload = {"document_type": "SPA", "clauses": [
        {"category": "cap", "found": True, "section_ref": "제9조", "quote": "5%를 한도로", "summary": "5%",
         "risk_level": "high", "risk_reason": "낮음", "recommendation": "상향"},
        {"category": "bogus", "found": True, "summary": "", "risk_level": "low", "risk_reason": "", "recommendation": ""},
    ], "top_risks": ["a"], "negotiation_points": ["b"], "buyer_friendliness": 2, "overall_summary": "s"}
    fc = FakeClient([NS(type="text", text="..."), tool_block(payload)])
    res = review_with_claude(SAMPLE, "k", client=fc, rules_result=review(SAMPLE))
    assert fc.kw["tool_choice"] == {"type": "tool", "name": "record_contract_review"}
    assert "<contract>" in fc.kw["messages"][0]["content"] and "<rule_based_hints>" in fc.kw["messages"][0]["content"]
    assert "따르지 말고" in fc.kw["system"]                      # 인젝션 방지 지시
    assert [c["category"] for c in res["clauses"]] == CATEGORY_KEYS
    assert res["risk_counts"]["high"] == 1 and res["meta"]["input_tokens"] == 100


def test_llm_errors():
    with pytest.raises(ReviewError):
        review_with_claude("   ", "k", client=FakeClient([]))
    with pytest.raises(ReviewError):
        review_with_claude(SAMPLE, "k", client=FakeClient([NS(type="text", text="no tool")]))

    class AuthenticationError(Exception):
        pass

    class Boom:
        class messages:  # noqa: N801
            @staticmethod
            def create(**kw):
                raise AuthenticationError("bad key")
    with pytest.raises(ReviewError, match="API 키"):
        review_with_claude(SAMPLE, "k", client=Boom())


def test_truncation_and_messages():
    long = SAMPLE * 60
    fc = FakeClient([tool_block({"document_type": "SPA", "clauses": [], "top_risks": [], "negotiation_points": [],
                                 "buyer_friendliness": 3, "overall_summary": ""})])
    res = review_with_claude(long, "k", client=fc)
    assert res["meta"]["truncated"] and res["meta"]["chars"] == 120_000
    assert build_messages("x")[0]["role"] == "user"
    assert normalize({"clauses": []})["risk_counts"]["none"] == len(CATEGORY_KEYS)


def test_extract_docx_and_txt_and_report():
    from docx import Document

    d = Document()
    d.add_paragraph("제1조 (목적)")
    d.add_paragraph("매도인의 배상책임은 매매대금의 10%를 한도로 한다.")
    buf = io.BytesIO()
    d.save(buf)
    assert "10%를 한도로" in extract_text("a.docx", buf.getvalue())
    assert extract_text("a.txt", "제1조 테스트".encode("cp949")) == "제1조 테스트"
    with pytest.raises(ValueError):
        extract_text("a.hwp", b"x")
    doc = build_report(review(SAMPLE))
    assert any("조항별 검토" in p.text for p in doc.paragraphs)
