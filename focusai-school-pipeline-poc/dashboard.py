"""FocusAI School-Info Pipeline - 로컬 웹 대시보드

실행: streamlit run dashboard.py
"""

import queue
import threading
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import set_key

import focusai_school_pipeline_poc as pipeline

st.set_page_config(page_title="FocusAI School-Info Pipeline", page_icon=":school:", layout="wide")

ENV_PATH = Path(__file__).resolve().parent / ".env"


def _persist_config_to_env(
    school_name: str, schoolinfo_key: str, anthropic_key: str, gemini_key: str, llm_provider: str
) -> None:
    """사이드바에 입력한 값을 .env에 저장해서 다음에 다시 열었을 때 자동으로 채워지게 한다."""
    if not ENV_PATH.exists():
        ENV_PATH.touch()
    if school_name:
        set_key(str(ENV_PATH), "TARGET_SCHOOL_NAME", school_name)
    if schoolinfo_key:
        set_key(str(ENV_PATH), "SCHOOLINFO_API_KEY", schoolinfo_key)
    if anthropic_key:
        set_key(str(ENV_PATH), "ANTHROPIC_API_KEY", anthropic_key)
    if gemini_key:
        set_key(str(ENV_PATH), "GEMINI_API_KEY", gemini_key)
    set_key(str(ENV_PATH), "LLM_PROVIDER", llm_provider)


# ---------------------------------------------------------------------------
# 스레드 간 공유 자원 (백그라운드 파이프라인 스레드 <-> Streamlit 스크립트 스레드)
# st.cache_resource는 세션 재실행 사이에도, 스레드 사이에도 같은 객체를 돌려준다.
# ---------------------------------------------------------------------------
@st.cache_resource
def get_log_queue() -> "queue.Queue[str]":
    return queue.Queue()


@st.cache_resource
def get_captcha_request_queue() -> "queue.Queue[dict]":
    return queue.Queue()


@st.cache_resource
def get_captcha_answer_queue() -> "queue.Queue[str | None]":
    return queue.Queue()


@st.cache_resource
def get_run_state() -> dict:
    return {"running": False, "finished": False}


log_q = get_log_queue()
captcha_req_q = get_captcha_request_queue()
captcha_ans_q = get_captcha_answer_queue()
run_state = get_run_state()

st.session_state.setdefault("log_lines", [])
st.session_state.setdefault("captcha_request", None)


def _web_captcha_prompt(shot_path, context_label: str, attempt: int, max_attempts: int):
    """백그라운드 파이프라인 스레드에서 호출된다. 이 화면에 CAPTCHA 요청을 올려두고,
    사람이 아래 폼에서 답을 제출(또는 건너뛰기)할 때까지 블로킹으로 기다린다.
    CAPTCHA를 읽고 답을 아는 건 100% 사람이며, 이 함수는 전달 통로일 뿐이다."""
    captcha_req_q.put(
        {"path": str(shot_path), "label": context_label, "attempt": attempt, "max": max_attempts}
    )
    return captcha_ans_q.get()  # 사람이 웹에서 제출할 때까지 대기


def _run_pipeline(
    school_name: str,
    schoolinfo_key: str,
    anthropic_key: str,
    gemini_key: str,
    llm_provider: str,
    captcha_interactive: bool,
) -> None:
    pipeline.TARGET_SCHOOL_NAME = school_name
    pipeline.SCHOOLINFO_API_KEY = schoolinfo_key
    pipeline.ANTHROPIC_API_KEY = anthropic_key
    pipeline.GEMINI_API_KEY = gemini_key
    pipeline.LLM_PROVIDER = llm_provider
    pipeline.CAPTCHA_INTERACTIVE_MODE = captcha_interactive
    pipeline.set_captcha_prompt_fn(_web_captcha_prompt)
    handler = pipeline.add_log_sink(log_q.put)
    try:
        pipeline.main()
    except Exception as e:
        log_q.put(f"[치명적 오류] {e}")
    finally:
        pipeline.remove_log_sink(handler)
        run_state["running"] = False
        run_state["finished"] = True


# ---------------------------------------------------------------------------
# 사이드바: 설정 + 실행
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header(":material/settings: 설정")
    st.caption(".env에 저장된 값을 자동으로 불러옵니다. 필요하면 아래에서 직접 덮어쓸 수 있어요.")
    with st.form("config_form", border=False):
        school_name = st.text_input("대상 학교명", value=pipeline.TARGET_SCHOOL_NAME)
        schoolinfo_key = st.text_input(
            "SCHOOLINFO_API_KEY", value=pipeline.SCHOOLINFO_API_KEY, type="password"
        )
        st.divider()
        provider_options = ["gemini", "anthropic"]
        llm_provider = st.selectbox(
            "Track B LLM 공급자",
            provider_options,
            index=provider_options.index(pipeline.LLM_PROVIDER)
            if pipeline.LLM_PROVIDER in provider_options
            else 0,
            help="gemini: aistudio.google.com에서 무료 발급. anthropic: 결제 등록 필요, 품질이 더 좋음.",
        )
        gemini_key = st.text_input(
            "GEMINI_API_KEY", value=pipeline.GEMINI_API_KEY, type="password"
        )
        anthropic_key = st.text_input(
            "ANTHROPIC_API_KEY", value=pipeline.ANTHROPIC_API_KEY, type="password"
        )
        st.divider()
        captcha_interactive = st.checkbox("CAPTCHA를 이 화면에서 직접 풀기", value=True)
        col_run, col_save = st.columns(2)
        with col_run:
            run_clicked = st.form_submit_button(
                ":material/rocket_launch: 실행",
                disabled=run_state["running"],
                width="stretch",
            )
        with col_save:
            save_clicked = st.form_submit_button(":material/save: 저장만 하기", width="stretch")

    if (run_clicked or save_clicked) and (schoolinfo_key or anthropic_key or gemini_key or school_name):
        _persist_config_to_env(school_name, schoolinfo_key, anthropic_key, gemini_key, llm_provider)
        # 지금 이 프로세스의 pipeline 모듈에도 바로 반영 (재시작 없이 즉시 자동완성되게)
        pipeline.TARGET_SCHOOL_NAME = school_name or pipeline.TARGET_SCHOOL_NAME
        pipeline.SCHOOLINFO_API_KEY = schoolinfo_key or pipeline.SCHOOLINFO_API_KEY
        pipeline.ANTHROPIC_API_KEY = anthropic_key or pipeline.ANTHROPIC_API_KEY
        pipeline.GEMINI_API_KEY = gemini_key or pipeline.GEMINI_API_KEY
        pipeline.LLM_PROVIDER = llm_provider

    if save_clicked:
        st.toast("설정을 .env에 저장했습니다.", icon=":material/save:")

    if run_clicked and not run_state["running"]:
        st.session_state.log_lines = []
        st.session_state.captcha_request = None
        while not log_q.empty():
            log_q.get()
        while not captcha_req_q.empty():
            captcha_req_q.get()
        run_state["running"] = True
        run_state["finished"] = False
        threading.Thread(
            target=_run_pipeline,
            args=(school_name, schoolinfo_key, anthropic_key, gemini_key, llm_provider, captcha_interactive),
            daemon=True,
        ).start()
        st.rerun()

    if run_state["running"]:
        st.info(":material/hourglass_top: 실행 중...")
    elif run_state["finished"]:
        st.success(":material/check_circle: 마지막 실행 완료")

st.title(":material/school: FocusAI School-Info Pipeline")
st.caption("진성고등학교 데이터 수집 결과를 확인하고, 필요하면 여기서 다시 실행하세요.")


@st.fragment(run_every="1s")
def live_panel() -> None:
    while not log_q.empty():
        st.session_state.log_lines.append(log_q.get())
    if st.session_state.captcha_request is None and not captcha_req_q.empty():
        st.session_state.captcha_request = captcha_req_q.get()

    if st.session_state.captcha_request:
        req = st.session_state.captcha_request
        st.warning(f":material/lock: CAPTCHA 확인 필요 - {req['label']} (시도 {req['attempt']}/{req['max']})")
        col_img, col_form = st.columns([1, 2])
        with col_img:
            st.image(req["path"], width=220)
        with col_form:
            with st.form("captcha_form", clear_on_submit=True, border=False):
                answer = st.text_input("화면에 보이는 문자를 입력하세요", label_visibility="visible")
                submitted = st.form_submit_button("제출")
            skip_clicked = st.button("건너뛰기")
            if submitted:
                captcha_ans_q.put(answer)
                st.session_state.captcha_request = None
                st.rerun()
            if skip_clicked:
                captcha_ans_q.put(None)
                st.session_state.captcha_request = None
                st.rerun()

    with st.expander("실행 로그", expanded=run_state["running"]):
        st.code("\n".join(st.session_state.log_lines[-300:]) or "로그 없음", language="log")


live_panel()

st.divider()

# ---------------------------------------------------------------------------
# 결과 뷰어
# ---------------------------------------------------------------------------
tab_data, tab_a, tab_b, tab_achieve, tab_files, tab_queue = st.tabs(
    ["통합 데이터", "Track A 정량", "Track B 정성", "학업성취(웹)", "다운로드 파일", "수동검토 대기열"]
)

xlsx_path = pipeline.OUTPUT_XLSX_PATH
if xlsx_path.exists():
    sheets = pd.read_excel(xlsx_path, sheet_name=None)
    for tab, sheet_name in [
        (tab_data, "통합_FocusAI데이터"),
        (tab_a, "TrackA_정량원본"),
        (tab_b, "TrackB_정성원본"),
        (tab_achieve, "TrackA_학업성취_원본"),
    ]:
        with tab:
            df = sheets.get(sheet_name, pd.DataFrame())
            if df.empty:
                st.info("데이터가 없습니다.")
            else:
                st.dataframe(df, width="stretch")
else:
    for tab in (tab_data, tab_a, tab_b, tab_achieve):
        with tab:
            st.info("아직 결과 파일이 없습니다. 왼쪽에서 파이프라인을 실행하세요.")

with tab_files:
    files = sorted(pipeline.DOWNLOAD_DIR.glob("*"))
    if files:
        for f in files:
            size_kb = f.stat().st_size / 1024
            with open(f, "rb") as fh:
                st.download_button(f"{f.name} ({size_kb:.0f} KB)", fh.read(), file_name=f.name, key=str(f))
    else:
        st.info("다운로드된 파일이 없습니다.")

with tab_queue:
    queue_csv = pipeline.LOG_DIR / "manual_review_queue.csv"
    if queue_csv.exists():
        st.dataframe(pd.read_csv(queue_csv), width="stretch")
    else:
        st.info("수동 검토 대기 항목이 없습니다.")
