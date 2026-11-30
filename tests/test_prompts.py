from t2s_agent.prompts import selector_instruction, writer_instruction


def test_selector_instruction_contents() -> None:
    text = selector_instruction("서울 고객 수는?", "- orders | 주문 | a", None)
    assert "서울 고객 수는?" in text and "- orders | 주문 | a" in text
    assert "오류" not in text


def test_writer_instruction_contents() -> None:
    text = writer_instruction("서울 고객 수는?", "# orders\n{x}", "E1")
    assert "# orders\n{x}" in text and "E1" in text
    assert "EXTRACT" in text and "SELECT" in text
