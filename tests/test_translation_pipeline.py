"""占位保护、术语裁剪注入、断点续翻、QA 告警与人工审校 locked 防覆盖测试。"""

from __future__ import annotations

from pathlib import Path

from duskport.models import CharacterPersona, DuskIRLine, GlossaryData, GlossaryTerm
from duskport.translate.glossary import GlossaryStore
from duskport.translate.guard import PlaceholderGuard
from duskport.translate.pipeline import TranslationPipeline
from duskport.translate.provider import MockProvider
from duskport.translate.qa import TranslationQA
from duskport.translate.review import export_review_csv, import_review_csv


def test_placeholder_guard_protect_and_detect_damage() -> None:
    guard = PlaceholderGuard()
    src = '「[ruby text="あおい"]葵ちゃん[r]おはよう！」[p]'
    prot, mapping = guard.protect(src)
    assert "⟦T0⟧" in prot
    assert len(mapping) == 3

    restored, errs = guard.restore(prot.replace("おはよう", "早上好"), mapping)
    assert errs == []
    assert restored == '「[ruby text="あおい"]葵ちゃん[r]早上好！」[p]'

    # 模拟模型丢失一个锚点
    damaged = prot.replace("⟦T2⟧", "")
    _res2, errs2 = guard.restore(damaged, mapping)
    assert len(errs2) == 1
    assert "⟦T2⟧" in errs2[0]


def test_glossary_dynamic_filtering() -> None:
    store = GlossaryStore(
        GlossaryData(
            characters=[
                CharacterPersona(src="葵", dst="葵", first_person="私"),
                CharacterPersona(src="未登场", dst="未登场"),
            ],
            terms=[
                GlossaryTerm(src="桜ヶ丘学園", dst="樱丘学园"),
                GlossaryTerm(src="未使用", dst="未使用"),
            ],
        )
    )
    chunk = [DuskIRLine(id="1", file="a.ks", line_no=1, speaker="葵", src="桜ヶ丘学園へ行こう")]
    chars, terms = store.filter_for_chunk(chunk)
    assert [c.src for c in chars] == ["葵"]
    assert [t.src for t in terms] == ["桜ヶ丘学園"]


def test_pipeline_resume_qa_and_locked_review(tmp_path: Path) -> None:
    ir = [
        DuskIRLine(id="a.ks:1:text", file="a.ks", line_no=1, speaker="葵", src="桜ヶ丘学園だよ！[p]"),
        DuskIRLine(id="a.ks:2:text", file="a.ks", line_no=2, speaker="蓮", src="おはよう。[r]行こう。[p]"),
    ]
    prompts_dir = Path(__file__).resolve().parents[1] / "configs" / "prompts"
    glossary = GlossaryStore(GlossaryData(terms=[GlossaryTerm(src="桜ヶ丘学園", dst="樱丘学园")]))
    cache_path = tmp_path / "translation_cache.jsonl"

    mock = MockProvider()
    pipeline = TranslationPipeline(mock, prompts_dir=prompts_dir, glossary=glossary, chunk_size=10)
    merged1, _issues1 = pipeline.run(ir, cache_path=cache_path)
    assert mock.call_count == 1
    assert "[p]" in merged1[0].dst
    assert "[r]" in merged1[1].dst

    # 断点续翻：第二次执行 0 次重复调用
    merged2, _issues2 = pipeline.run(ir, cache_path=cache_path)
    assert mock.call_count == 1
    assert merged2[0].dst == merged1[0].dst

    # 模拟 QA 检出假名残留与术语未命中
    qa = TranslationQA(glossary=glossary, max_line_width=28)
    bad_line = DuskIRLine(id="x", file="a.ks", line_no=3, src="桜ヶ丘学園", dst="ここ是学校")
    issues = qa.check_line(bad_line)
    codes = {i.code for i in issues}
    assert "KANA_RESIDUAL" in codes
    assert "GLOSSARY_MISS" in codes

    # 人工审校导出 CSV -> 修改第 1 行并回导锁定 -> 重跑翻译不覆盖
    csv_path = tmp_path / "review.csv"
    export_review_csv(merged2, csv_path)
    csv_text = csv_path.read_text(encoding="utf-8-sig")
    csv_text = csv_text.replace(merged2[0].dst, "人工精校：这里是樱丘学园！[p]")
    csv_path.write_text(csv_text, encoding="utf-8-sig")

    reloaded, updated = import_review_csv(csv_path, merged2)
    assert updated == 1
    assert reloaded[0].status == "locked"
    from duskport.translate.pipeline import save_ir_jsonl
    save_ir_jsonl(cache_path, reloaded)

    mock2 = MockProvider()
    pipeline2 = TranslationPipeline(mock2, prompts_dir=prompts_dir, glossary=glossary)
    final_lines, _ = pipeline2.run(ir, cache_path=cache_path)
    assert mock2.call_count == 0
    assert final_lines[0].dst == "人工精校：这里是樱丘学园！[p]"


def test_qa_splits_nl_tag_for_line_width() -> None:
    qa = TranslationQA(max_line_width=16)
    line = DuskIRLine(
        id="cap0:seg001:t00",
        file="cap0",
        line_no=1,
        src="テスト[nl]テスト[nl]テスト",
        dst="今天放学之后去旧校舍看看[nl]听说三楼的女厕所里有花子[nl]不过大家好像都有点害怕呢[ctrl:8408]",
    )
    issues = qa.check_line(line)
    assert all(i.code != "LINE_TOO_WIDE" for i in issues)
