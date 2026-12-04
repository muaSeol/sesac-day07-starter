"""7일차 채점 스크립트: 확인 문항의 답에 정답 낱말이 있는지 봅니다.

노트북이 가져와 씁니다. 이 파일은 고치지 않습니다. 맞힌 문항 수는 방식끼리 비교하는 숫자이고 합격 기준이 아닙니다.

- 맞힘: 모델의 답에 정답 낱말이 들어 있으면 맞힘입니다. 띄어쓰기와 영문 대소문자 차이는 따지지 않습니다
- 보낸 컨텍스트에 정답 낱말: 확인 문항과 함께 보낸 메시지(시스템 프롬프트, 요약, 대화) 안에 정답 낱말이 있었는지입니다.
  컨텍스트에 없었는데 맞혔거나, 있었는데 못 맞혔으면 답을 직접 읽어 봅니다
- 대본의 턴: 지원자 대본에서 정답 낱말이 나온 턴 번호입니다(대본의 첫 줄이 0턴)
- 입력 토큰: 확인 문항을 보낸 호출의 입력 토큰(usage_metadata 의 input_tokens)을 문항 수로 나눈 평균입니다
"""

import json
import unicodedata


def normalize(text):
    """띄어쓰기를 지우고 영문을 소문자로 바꿉니다."""
    text = unicodedata.normalize("NFKC", str(text))
    return "".join(text.split()).casefold()


def contains(text, word):
    """text 에 word 가 들어 있으면 True. word 가 비었거나 None 이면 False."""
    if word is None:
        return False
    word = normalize(word)
    return bool(word) and word in normalize(text)


def _content(message):
    """메시지나 답에서 글자만 꺼냅니다."""
    content = getattr(message, "content", message)
    return content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)


def script_turns(script, word):
    """대본(한 줄이 한 턴인 리스트)에서 word 가 나온 턴 번호 리스트."""
    return [n for n, line in enumerate(script) if contains(line, word)]


def context_has(messages, word):
    """확인 문항(맨 끝 메시지) 앞의 메시지들에 word 가 있으면 True."""
    return any(contains(_content(m), word) for m in list(messages)[:-1])


def _turns_text(turns):
    """턴 번호 리스트를 '3, 5' 꼴의 글로 바꿉니다. 비었으면 '없음'."""
    return ", ".join(str(n) for n in turns) if turns else "없음"


def _short(text, size=60):
    """긴 답을 size 글자까지만 보여 줍니다."""
    text = " ".join(str(text).split())
    return text if len(text) <= size else text[:size] + "..."


def show_checks(name, runs, checks, script):
    """한 방식의 확인 문항 결과를 표로 보여 주고 요약을 돌려줍니다.

    runs 는 문항 순서대로 (보낸 메시지 리스트, 모델의 답) 짝을 담은 리스트입니다.
    돌려주는 값: {"맞힘": 맞힌 문항 수, "문항": 문항 수, "입력 토큰": 평균, "빠진 사실": ["정답 낱말(턴)", ...]}
    """
    print(f"[{name}]")
    if not runs:
        print("보낸 확인 문항이 없습니다. 이 셀의 TODO를 채웠는지, 확인 문항을 적은 셀을 실행했는지 봅니다.")
        return {"맞힘": 0, "문항": 0, "입력 토큰": 0, "빠진 사실": []}
    print("문항 | 정답 낱말 | 대본의 턴 | 보낸 컨텍스트에 정답 낱말 | 맞힘 | 답")
    hits, tokens, missed = 0, [], []
    for i, ((messages, response), (question, word)) in enumerate(zip(runs, checks), start=1):
        answer = _content(response)
        hit = contains(answer, word)
        hits += hit
        usage = getattr(response, "usage_metadata", None) or {}
        tokens.append(usage.get("input_tokens") or 0)
        found = script_turns(script, word)
        if not hit:
            missed.append(f"{word}({_turns_text(found)})")
        sent = "있음" if context_has(messages, word) else "없음"
        print(f"{i} | {word} | {_turns_text(found)} | {sent} | {'맞힘' if hit else '-'} | {_short(answer)}")
    average = round(sum(tokens) / len(tokens)) if tokens else 0
    print(f"맞힌 문항 {hits}개 / {len(tokens)}개, 확인 문항 호출의 입력 토큰 평균 {average:,}")
    return {"맞힘": hits, "문항": len(tokens), "입력 토큰": average, "빠진 사실": missed}


def show_methods(scores):
    """방식마다 맞힌 문항 수, 입력 토큰, 빠진 사실을 한 표로 보여 줍니다. scores 는 {방식 이름: show_checks 의 결과}."""
    print("방식 | 맞힌 문항 | 입력 토큰(평균) | 빠진 사실(대본의 턴)")
    for name, result in scores.items():
        missed = ", ".join(result["빠진 사실"]) if result["빠진 사실"] else "-"
        print(f"{name} | {result['맞힘']}/{result['문항']} | {result['입력 토큰']:,} | {missed}")


def show_facts(checks, script, posting=None):
    """확인 문항마다 정답 낱말이 대본 몇 턴에 나오는지, 공고 JSON 과 확인 문항에 있는지 보여 줍니다."""
    if not checks:
        print("묶은 문항이 없습니다. 위 셀의 따옴표 사이에 확인 문항과 정답 낱말을 적고 두 셀을 다시 실행합니다.")
        return
    posting_text = json.dumps(posting, ensure_ascii=False) if posting is not None else ""
    print(f"묶은 문항 {len(checks)}개")
    print("문항 | 정답 낱말 | 대본에서 나온 턴 | 공고 JSON 에 있음 | 확인 문항에 있음 | 확인 문항")
    for i, (question, word) in enumerate(checks, start=1):
        in_posting = "있음" if contains(posting_text, word) else "없음"
        in_question = "있음" if contains(question, word) else "없음"
        print(f"{i} | {word} | {_turns_text(script_turns(script, word))} | {in_posting} | {in_question} | {question}")
