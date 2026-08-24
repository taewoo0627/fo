"""
FocusAI - School-Info Zero-Touch Auto-Pipeline (PoC)
=====================================================
대상 학교 1곳(기본값: 진성고등학교)에 대해

  Track A) 학교알리미 Open API   -> 교과별 학업성취사항 등 정량 데이터
  Track B) 학교알리미 웹사이트   -> 교과별 교수학습 및 평가계획 / 학업성적관리규정 첨부파일(HWP/PDF)

를 무인으로 수집하고, LLM으로 비정형 문서를 정형 스키마로 추출한 뒤 두 트랙을 병합하여
`focusai_school_data_poc.xlsx` 로 출력한다.

정책상 구현하지 않은 것
------------------------
학교알리미는 자동화 접근을 막기 위해 CAPTCHA를 사용할 수 있다. 이 스크립트는 CAPTCHA를
'자동으로 우회'하지 않는다. 대신 감지 즉시 해당 문서를 건너뛰고 logs/manual_review_queue.csv
에 기록하여 사람이 나중에 수동으로 처리할 수 있게 한다. (요청하신 "예외 처리 요건" — 캡챠
인식 실패 시 에러 로그 후 다음 단계 진행 — 을 그대로 따른 것이며, 무인 파이프라인이 CAPTCHA
때문에 멈추지 않는다는 목표는 동일하게 달성된다.)

Track B는 실제로 끝까지 실행해서 검증했다 (2026-08-18, headless Playwright)
--------------------------------------------------------------------------
진성고등학교로 실제 schoolinfo.go.kr에 접속 → 검색 → 학교 상세 팝업 진입 → '학업성취사항'
탭 → '교과별(학년별) 교수학습 및 평가계획' 문서 → 첨부파일 2건(HWP)을 실제로 다운로드하는
전 과정을 이 스크립트의 collect_attachments()로 직접 실행해 성공을 확인했다. CAPTCHA는
이 흐름에서 나타나지 않았다(사이트가 항상 띄우는 건 아님 — 감지 로직은 계속 살아있음).
확인된 실제 흐름:
  1) /ei/ss/pneiss_a03_s0.do 접속 → 이벤트 팝업(.layerpopup_close) 닫기
  2) #searchWord 에 학교명 타이핑(자동완성 AJAX: POST /ei/ss/pneiss_a04_s0/getSchoolList.do)
     → #searchWordList 의 첫 제안 클릭 (학교급/시도/시군구/학교가 자동으로 채워짐)
  3) #webSearchButton 클릭 → 새 팝업 창(Pneiss_b01_s0.do)에 학교 상세정보가 뜸
     (주의: 헤더 우상단의 #SEARCH_KEYWORD 검색창은 '학교명+공시항목명' 전용 퀵서치라
     이 목적에는 안 맞음 — 실제로 시도해보고 확인함)
  4) '학업성취사항' 탭 클릭 → '교과별(학년별) 교수·학습 및 평가계획에 관한 사항' 링크 클릭
     → 같은 패널에 [① 교과별 평가계획.hwp] [② 학업성적관리규정.hwp] 두 첨부파일이 함께 뜸
  5) a.file_name 요소 클릭 → 실제 파일 다운로드 (Playwright download 이벤트로 캡처)
진성고등학교의 실제 파일: downloads/ 폴더에 실제로 받아둔 2개 HWP를 그대로 남겨뒀다
(LOCAL_SAMPLE_DOCS_DIR 없이 실행해도 되지만, LLM 단계만 먼저 테스트하고 싶다면
LOCAL_SAMPLE_DOCS_DIR=<이 프로젝트 경로>/downloads 로 재사용 가능).

발견한 중요한 한계: HWP 표(table) 안의 내용이 통째로 사라짐
--------------------------------------------------------------------------
pyhwp(hwp5txt)로 실제 다운로드한 '교수학습 평가계획.hwp'를 추출해보니, 학년/과목 구조는
잡히지만 정작 사용자가 원하는 과목별 지필고사·수행평가 반영비율 수치가 들어있는 표 내용이
전부 `<표>` placeholder로 대체되어 사라진다(667자만 추출, 대부분 빈 줄). hwp5html(HTML 변환,
표를 보존해야 정상)도 같은 파일로 테스트했지만 8분 넘게 응답이 없어 이번 세션에서는 확정하지
못했다 — 실제 배포 전 반드시 사람이 재검증해야 하는 항목이다(아래 "네가 할 일" 참고).
반면 학업성적관리규정.hwp(표보다 줄글 위주)는 40,377자가 온전히 추출되어 '지필고사',
'수행평가', '반영비율' 등 핵심 키워드가 포함된 문장이 그대로 살아있음을 확인했다 — 이 문서는
LLM 정형화 단계가 잘 작동할 가능성이 높다.

여전히 검증이 필요한 부분
--------------------------------------------------------------------------
- Track A 요청 URL/파라미터/응답 필드명: data.go.kr의 학교알리미 공시정보 Open API 상세
  스펙("Open API 설명" 문서)은 로그인 후에만 열람 가능해 필드명까지는 확인하지 못했다.
  SCHOOLINFO_ACHIEVEMENT_ENDPOINT 및 요청 파라미터를 실제 명세서 기준으로 교체해야 한다.
  (참고: 같은 '학업성취사항' 탭의 '교과별 학업성취 사항' 항목이 화면에 표로도 노출되므로,
  API 발급이 막히면 이 화면을 Track B와 같은 방식으로 스크레이핑하는 것도 대안이 될 수 있다.)
- 위에서 설명한 HWP 표 내용 손실 문제의 해결책(hwp5html 재시도, 또는 LibreOffice
  `--headless --convert-to html`로 변환 후 표 파싱 등).
"""

from __future__ import annotations

import glob
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

import anthropic
import pandas as pd
import requests
from dotenv import load_dotenv
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

load_dotenv()

import logging
import os


def _find_binary(name: str, glob_patterns: list[str]) -> Optional[str]:
    """PATH에서 먼저 찾고, 없으면 흔한 설치 경로를 직접 뒤진다. Windows에서 winget/pip로
    막 설치한 도구는 현재 셸의 PATH에 아직 반영되지 않은 경우가 많아(재시작 필요), PATH에만
    의존하면 매번 사람이 셸을 재시작하거나 PATH를 수동으로 고쳐야 한다 — 그 수고를 없앤다."""
    found = shutil.which(name)
    if found:
        return found
    for pattern in glob_patterns:
        matches = sorted(glob.glob(os.path.expandvars(pattern)))
        if matches:
            return matches[-1]
    return None


TESSERACT_CMD = _find_binary(
    "tesseract",
    [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ],
)
_pdftoppm_path = _find_binary(
    "pdftoppm",
    [
        r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\oschwartz10612.Poppler_*\poppler-*\Library\bin\pdftoppm.exe",
        r"C:\Program Files\poppler-*\Library\bin\pdftoppm.exe",
    ],
)
POPPLER_BIN_DIR = str(Path(_pdftoppm_path).parent) if _pdftoppm_path else None

HWP5TXT_CMD = _find_binary(
    "hwp5txt",
    [
        r"%LOCALAPPDATA%\Packages\PythonSoftwareFoundation.Python.*\LocalCache\local-packages\Python*\Scripts\hwp5txt.exe",
        str(Path(sys.prefix) / "Scripts" / "hwp5txt.exe"),
    ],
)
HWP5HTML_CMD = _find_binary(
    "hwp5html",
    [
        r"%LOCALAPPDATA%\Packages\PythonSoftwareFoundation.Python.*\LocalCache\local-packages\Python*\Scripts\hwp5html.exe",
        str(Path(sys.prefix) / "Scripts" / "hwp5html.exe"),
    ],
)
# hwp5html은 표(table) 내용까지 보존하지만 대용량 문서에서 오래 걸린다 — 같은 2MB 문서로
# 두 번 실측했는데 한 번은 ~14분에 끝났고 한 번은 20분을 넘겨 타임아웃됐다(변동폭이 큼).
# hwp5txt는 수 초 내지만 표 내용이 통째로 사라진다(실측 확인됨). 무인 배치 파이프라인이므로
# 기본값은 넉넉하게 잡아 "정확도 우선"(표 보존)으로 두고, 필요시 .env에서 조정.
HWP_EXTRACTION_TIMEOUT_SEC = int(os.getenv("HWP_EXTRACTION_TIMEOUT_SEC", "12000"))

# ---------------------------------------------------------------------------
# 경로 / 설정
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DOWNLOAD_DIR = BASE_DIR / "downloads"
LOG_DIR = BASE_DIR / "logs"
DOWNLOAD_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

# 진성고등학교 실측값. NEIS(open.neis.go.kr)와 학교알리미 자체 Open API는 서로 다른
# 학교코드 체계를 쓴다 — 실제 발급받은 인증키로 호출해 직접 확인함(2026-08-19):
#   NEIS 학교코드(SD_SCHUL_CODE) = 7530207, NEIS 시도교육청코드 = J10
#   학교알리미 자체 내부코드(SCHUL_CODE) = S090000807 (Open API 응답에만 등장, 입력값으로는 불필요)
#   학교알리미 Open API는 학교 자체 코드 대신 시도코드/시군구코드로 목록을 받아 학교명으로
#   필터링하는 방식이다: 경기도=41, 광명시=41210 (schoolinfo.go.kr 제공 시도시군구코드.xlsx 기준)
TARGET_SCHOOL_NAME = os.getenv("TARGET_SCHOOL_NAME", "진성고등학교")
OUTPUT_XLSX_PATH = BASE_DIR / "focusai_school_data_poc.xlsx"

SCHOOLINFO_API_KEY = os.getenv("SCHOOLINFO_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5")

# Track B의 LLM 정형화 단계에 어느 공급자를 쓸지: "anthropic" 또는 "gemini".
# Gemini는 aistudio.google.com에서 카드 등록 없이 무료로 키를 받을 수 있다(요청 빈도 제한 있음).
# Anthropic 계정에 결제를 등록하면 언제든 LLM_PROVIDER=anthropic으로 다시 돌릴 수 있다.
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")

# 실제 발급키로 호출해 검증된 학교알리미 자체 Open API (2026-08-19).
# 중요: 이 API는 apiType='0'(학교기본정보) 등 행정정보만 제공하며 '교과별 학업성취사항'은
# 포함하지 않는다 — 카탈로그 전 항목을 실제로 뒤져서 확인했다(아래 fetch_quant_achievement_data
# 함수 docstring 참고). 그 데이터는 학교알리미 웹사이트 화면에서만 볼 수 있고, 그 화면 자체가
# CAPTCHA로 보호돼 있음을 실제로 확인했다(스크린샷 확보, alt="보안문자(CAPTCHA)").
SCHOOLINFO_ACHIEVEMENT_ENDPOINT = os.getenv(
    "SCHOOLINFO_ACHIEVEMENT_ENDPOINT", "http://www.schoolinfo.go.kr/openApi.do"
)
SCHOOLINFO_API_TYPE_BASIC_INFO = os.getenv("SCHOOLINFO_API_TYPE_BASIC_INFO", "0")
SCHOOLINFO_SIDO_CODE = os.getenv("SCHOOLINFO_SIDO_CODE", "41")  # 경기도
SCHOOLINFO_SGG_CODE = os.getenv("SCHOOLINFO_SGG_CODE", "41210")  # 광명시
SCHOOLINFO_SCHUL_KND_CODE = os.getenv("SCHOOLINFO_SCHUL_KND_CODE", "04")  # 04=고등학교

SCHOOLINFO_HOME_URL = "https://www.schoolinfo.go.kr"
# 아래 선택자들은 모두 headless Playwright로 진성고등학교를 실제 검색→다운로드까지 끝까지
# 실행해 검증된 값이다 (2026-08-18). "학교별 공시정보" 페이지 기준.
SCHOOLINFO_DISCLOSURE_URL = os.getenv(
    "SCHOOLINFO_DISCLOSURE_URL", "https://www.schoolinfo.go.kr/ei/ss/pneiss_a03_s0.do"
)
SCHOOLINFO_SEARCH_INPUT_SELECTOR = os.getenv("SCHOOLINFO_SEARCH_INPUT_SELECTOR", "#searchWord")
SCHOOLINFO_SEARCH_RESULT_LIST_SELECTOR = os.getenv("SCHOOLINFO_SEARCH_RESULT_LIST_SELECTOR", "#searchWordList")
SCHOOLINFO_SEARCH_BUTTON_SELECTOR = os.getenv("SCHOOLINFO_SEARCH_BUTTON_SELECTOR", "#webSearchButton")
SCHOOLINFO_ACHIEVEMENT_TAB_TEXT = os.getenv("SCHOOLINFO_ACHIEVEMENT_TAB_TEXT", "학업성취사항")
SCHOOLINFO_ATTACHMENT_LINK_SELECTOR = os.getenv("SCHOOLINFO_ATTACHMENT_LINK_SELECTOR", "a.file_name")

# CAPTCHA 사람-대신-입력 모드. 기본값 false(무인 배치용): CAPTCHA를 만나면 자동 우회 없이
# 건너뛰고 manual_review_queue.csv에 기록한다. true로 켜면 CAPTCHA 이미지 부분만 캡처해
# 사람에게 보여주고, 사람이 읽어서 입력한 값을 그대로 폼에 제출한다 — 인식/추측은 100%
# 사람이 하며, 자동 OCR/AI로 답을 맞히는 로직은 없다. 실제 CAPTCHA 화면(진성고등학교
# '교과별 학업성취 사항')으로 셀렉터까지 실측 확인함: 이미지 alt="보안문자(CAPTCHA)",
# 입력창 name="passLine", 제출버튼 class="cap_btn sumit".
CAPTCHA_INTERACTIVE_MODE = os.getenv("CAPTCHA_INTERACTIVE_MODE", "false").strip().lower() == "true"
CAPTCHA_MAX_ATTEMPTS = int(os.getenv("CAPTCHA_MAX_ATTEMPTS", "3"))
CAPTCHA_SHOT_DIR = BASE_DIR / "captcha_shots"
CAPTCHA_SHOT_DIR.mkdir(exist_ok=True)
SCHOOLINFO_CAPTCHA_IMG_SELECTOR = os.getenv(
    "SCHOOLINFO_CAPTCHA_IMG_SELECTOR", ".capture_img img, img[alt*='CAPTCHA' i]"
)
SCHOOLINFO_CAPTCHA_INPUT_SELECTOR = os.getenv("SCHOOLINFO_CAPTCHA_INPUT_SELECTOR", "input[name='passLine']")
SCHOOLINFO_CAPTCHA_SUBMIT_SELECTOR = os.getenv("SCHOOLINFO_CAPTCHA_SUBMIT_SELECTOR", "button.cap_btn.sumit")

TARGET_DOC_TITLE_PATTERNS = [
    re.compile(r"교과.*교수.*학습.*평가\s*계획"),
    re.compile(r"학업성적관리\s*규정"),
    re.compile(r"교과별\s*학업성취\s*사항"),
]

SUBJECT_FIELD_CANDIDATES = ["과목명", "교과목명", "교과명", "SUBJECT_NM", "subjectName"]
MIN_TEXT_LENGTH_FOR_VALID_EXTRACTION = 50


# ---------------------------------------------------------------------------
# 로깅
# ---------------------------------------------------------------------------
def _setup_logger() -> logging.Logger:
    logger_ = logging.getLogger("focusai_pipeline")
    logger_.setLevel(logging.INFO)
    logger_.handlers.clear()

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(fmt)
    logger_.addHandler(stream_handler)

    log_file = LOG_DIR / f"pipeline_run_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(fmt)
    logger_.addHandler(file_handler)

    return logger_


logger = _setup_logger()


class _CallbackLogHandler(logging.Handler):
    """대시보드 등 외부에서 로그를 실시간으로 받아보고 싶을 때 붙이는 핸들러."""

    def __init__(self, callback: Callable[[str], None]):
        super().__init__()
        self.callback = callback

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.callback(self.format(record))
        except Exception:
            pass


def add_log_sink(callback: Callable[[str], None]) -> logging.Handler:
    """logger에 콜백 핸들러를 추가한다. 반환값을 remove_log_sink()에 넘기면 제거된다."""
    handler = _CallbackLogHandler(callback)
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S"))
    logger.addHandler(handler)
    return handler


def remove_log_sink(handler: logging.Handler) -> None:
    logger.removeHandler(handler)


# ---------------------------------------------------------------------------
# 실행 리포트 (모든 단계의 성공/실패/예외를 누적 -> 엑셀 시트로 출력)
# ---------------------------------------------------------------------------
@dataclass
class RunReport:
    entries: list[dict] = field(default_factory=list)

    def add(self, stage: str, status: str, detail: str = "") -> None:
        self.entries.append(
            {
                "시각": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "단계": stage,
                "상태": status,
                "상세": detail,
            }
        )

    def to_dataframe(self) -> pd.DataFrame:
        if not self.entries:
            return pd.DataFrame(columns=["시각", "단계", "상태", "상세"])
        return pd.DataFrame(self.entries)


# ---------------------------------------------------------------------------
# Track A: 학교알리미 Open API (정량 데이터)
# ---------------------------------------------------------------------------
@retry(
    reraise=True,
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    retry=retry_if_exception_type(requests.exceptions.ConnectionError),
)
def _call_schoolinfo_openapi(endpoint: str, params: dict) -> dict:
    resp = requests.get(endpoint, params=params, timeout=15)
    resp.raise_for_status()
    return resp.json()


def _extract_rows_from_api_payload(payload: Any) -> list[dict]:
    """학교알리미 자체 API({"resultCode","resultMsg","list":[...]}) 및 공공데이터포털류
    흔한 응답 포맷(response.body.items.item 등)을 방어적으로 언랩."""
    if isinstance(payload, list):
        return payload
    for path in (
        ("list",),  # 학교알리미 자체 Open API 실측 응답 형태 (2026-08-19 확인)
        ("response", "body", "items", "item"),
        ("response", "body", "items"),
        ("data",),
        ("items",),
    ):
        node: Any = payload
        for key in path:
            if isinstance(node, dict) and key in node:
                node = node[key]
            else:
                node = None
                break
        if node is not None:
            return [node] if isinstance(node, dict) else list(node)
    return []


def fetch_quant_achievement_data(school_name: str, report: RunReport) -> pd.DataFrame:
    """학교알리미 자체 Open API(apiType='0': 학교기본정보)를 호출해 시군구 내 학교 목록을
    받은 뒤 school_name으로 필터링한다. 실제 발급받은 인증키로 호출해 검증됨(2026-08-19).

    한계(실제 확인, 추측 아님): 이 API는 학교기본정보(주소/전화번호/설립일 등 행정정보)만
    제공하며 '교과별 학업성취사항'은 포함하지 않는다 — schoolinfo.go.kr의 'API 제공목록'
    페이지에 있는 모든 대/소분류(학사/학생, 재정/시설/설비, 보건/복지 하위 전 항목)를 직접
    확인했지만 '학업성취' 관련 항목이 전혀 없었다. 교과별 학업성취사항은 학교알리미
    웹사이트의 해당 화면에서만 볼 수 있는데, 그 화면 자체가 CAPTCHA(보안문자)로 보호되어
    있음을 실제 스크린샷으로 확인했다 — alt="보안문자(CAPTCHA)", src="/captcha/CaptChaImg.jsp".
    본 파이프라인은 CAPTCHA를 자동 우회하지 않으므로, 교과별 학업성취사항 자체는 현재
    시점에는 완전 무인 수집이 불가능하고 사람이 수동으로 확인해야 한다(수동 검토 대기열
    로직이 이 화면에서도 정상 작동함을 실제 검증함).
    """
    if not SCHOOLINFO_API_KEY:
        msg = "SCHOOLINFO_API_KEY 미설정 → Track A(정량 데이터) 수집을 건너뜁니다."
        logger.error(msg)
        report.add("TrackA_API", "SKIPPED", msg)
        return pd.DataFrame()

    params = {
        "apiKey": SCHOOLINFO_API_KEY,
        "apiType": SCHOOLINFO_API_TYPE_BASIC_INFO,
        "sidoCode": SCHOOLINFO_SIDO_CODE,
        "sggCode": SCHOOLINFO_SGG_CODE,
        "schulKndCode": SCHOOLINFO_SCHUL_KND_CODE,
    }
    try:
        payload = _call_schoolinfo_openapi(SCHOOLINFO_ACHIEVEMENT_ENDPOINT, params)
    except requests.exceptions.HTTPError as e:
        body = e.response.text.upper() if e.response is not None else ""
        status = e.response.status_code if e.response is not None else None
        if status == 429 or "LIMIT" in body:
            msg = f"학교알리미 API 호출 한도 초과: {e}"
            logger.error(msg)
            report.add("TrackA_API", "RATE_LIMITED", msg)
        else:
            msg = f"학교알리미 API HTTP 오류: {e}"
            logger.error(msg)
            report.add("TrackA_API", "FAILED", msg)
        return pd.DataFrame()
    except Exception as e:
        msg = f"학교알리미 API 호출 실패: {e}"
        logger.error(msg)
        report.add("TrackA_API", "FAILED", msg)
        return pd.DataFrame()

    if isinstance(payload, dict) and payload.get("resultCode") == "fail":
        msg = f"학교알리미 API 오류 응답: {payload.get('resultMsg')}"
        logger.error(msg)
        report.add("TrackA_API", "FAILED", msg)
        return pd.DataFrame()

    rows = _extract_rows_from_api_payload(payload)
    if not rows:
        msg = "API 응답에서 데이터 행을 찾지 못했습니다 (응답 스키마 확인 필요)."
        logger.warning(msg)
        report.add("TrackA_API", "EMPTY", msg)
        return pd.DataFrame()

    df = pd.json_normalize(rows)
    if "SCHUL_NM" in df.columns:
        filtered = df[df["SCHUL_NM"] == school_name]
        if not filtered.empty:
            df = filtered
        else:
            logger.warning(f"[TrackA_API] 응답에서 '{school_name}'을(를) 찾지 못해 지역 전체({len(df)}건)를 반환합니다.")
            report.add("TrackA_API", "PARTIAL", f"'{school_name}' 미발견, 지역 전체 {len(df)}건 반환")
    df.insert(0, "학교명", school_name)
    report.add("TrackA_API", "SUCCESS", f"{len(df)}건 수집 (학교기본정보 — 학업성취사항 아님, 위 함수 docstring 참고)")
    return df


# ---------------------------------------------------------------------------
# Track B: 학교알리미 웹사이트 첨부파일(HWP/PDF) 수집
#   - CAPTCHA는 자동 우회하지 않는다. 감지되면 즉시 스킵하고 수동 검토 대기열에 기록한다.
# ---------------------------------------------------------------------------
def _queue_for_manual_review(school_name: str, doc_title: str, url: str) -> None:
    queue_path = LOG_DIR / "manual_review_queue.csv"
    is_new = not queue_path.exists()
    with open(queue_path, "a", encoding="utf-8-sig", newline="") as f:
        if is_new:
            f.write("시각,학교명,문서명,URL,사유\n")
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        safe_title = doc_title.replace(",", " ")
        f.write(f"{ts},{school_name},{safe_title},{url},CAPTCHA 감지 - 자동 우회 미시도(정책상 수동 처리 필요)\n")


def _looks_like_captcha(page) -> bool:
    """실제 화면에 보이는 CAPTCHA 관련 요소만 탐지한다. (전체 페이지 소스 텍스트를 검사하면
    JS 주석 등에 우연히 섞인 'captcha' 문자열로 오탐하는 것을 실제로 확인했다 — 예:
    schoolinfo.go.kr의 엑셀다운로드 스크립트 내 `//isCaptcha : 'Y'` 주석.)"""
    selector = (
        "img[src*='captcha' i], iframe[src*='captcha' i], "
        "[class*='captcha' i], [id*='captcha' i]"
    )
    try:
        for el in page.locator(selector).all():
            try:
                if el.is_visible():
                    return True
            except Exception:
                continue
    except Exception:
        pass
    return False


def _default_console_captcha_prompt(shot_path: Path, context_label: str, attempt: int, max_attempts: int) -> Optional[str]:
    """기본(콘솔) 구현. 이미지 뷰어를 자동으로 띄우고 터미널에서 input()으로 답을 받는다."""
    if hasattr(os, "startfile"):
        try:
            os.startfile(shot_path)  # 기본 이미지 뷰어로 자동으로 열어줌 (Windows)
        except Exception:
            pass
    print(f"\n[CAPTCHA 확인 필요] {context_label}")
    print(f"이미지 파일: {shot_path}")
    answer = input(
        f"화면(또는 자동으로 뜬 이미지)에 보이는 문자를 입력하세요 "
        f"(시도 {attempt}/{max_attempts}, 그냥 Enter 시 건너뜀): "
    ).strip()
    return answer or None


# 사람에게 CAPTCHA를 보여주고 답을 받아오는 방법을 바꿀 수 있게 함수를 교체 가능하게 뺐다.
# 기본은 콘솔(input()). 웹 대시보드(dashboard.py)는 set_captcha_prompt_fn()으로 이 자리에
# "이미지를 웹 화면에 띄우고 사람이 웹에서 입력한 값을 반환하는" 함수를 꽂아넣는다.
# 어느 쪽이든 정답을 알아내는 건 100% 사람이고, 이 모듈은 '어디서 보여주고 어디에 제출할지'만
# 자동화한다 — CAPTCHA를 자동으로 인식/추측하는 로직은 없다.
CaptchaPromptFn = Callable[[Path, str, int, int], Optional[str]]
_captcha_prompt_fn: CaptchaPromptFn = _default_console_captcha_prompt


def set_captcha_prompt_fn(fn: CaptchaPromptFn) -> None:
    global _captcha_prompt_fn
    _captcha_prompt_fn = fn


def _solve_captcha_interactively(page, context_label: str, report: RunReport) -> bool:
    img_el = page.locator(SCHOOLINFO_CAPTCHA_IMG_SELECTOR).first
    if img_el.count() == 0:
        return False

    for attempt in range(1, CAPTCHA_MAX_ATTEMPTS + 1):
        shot_path = CAPTCHA_SHOT_DIR / f"{re.sub(r'[^0-9A-Za-z가-힣]+', '_', context_label)}_{int(time.time())}.png"
        try:
            img_el.screenshot(path=str(shot_path))
        except Exception as e:
            logger.error(f"[CAPTCHA] 이미지 캡처 실패: {e}")
            return False

        answer = _captcha_prompt_fn(shot_path, context_label, attempt, CAPTCHA_MAX_ATTEMPTS)
        if not answer:
            logger.info(f"[CAPTCHA] 사용자가 건너뜀: {context_label}")
            return False

        try:
            page.fill(SCHOOLINFO_CAPTCHA_INPUT_SELECTOR, answer)
            page.click(SCHOOLINFO_CAPTCHA_SUBMIT_SELECTOR)
            page.wait_for_timeout(1500)
        except Exception as e:
            logger.error(f"[CAPTCHA] 입력 제출 실패: {e}")
            return False

        if not _looks_like_captcha(page):
            logger.info(f"[CAPTCHA] 사람이 직접 해결함 ({attempt}번째 시도): {context_label}")
            report.add("Captcha", "SOLVED_BY_HUMAN", f"{context_label} ({attempt}번째 시도)")
            return True

        logger.warning(f"[CAPTCHA] 입력값이 틀렸거나 만료됨 - 새 이미지로 재시도: {context_label}")
        img_el = page.locator(SCHOOLINFO_CAPTCHA_IMG_SELECTOR).first
        if img_el.count() == 0:
            return False

    logger.warning(f"[CAPTCHA] 최대 시도({CAPTCHA_MAX_ATTEMPTS}회) 초과: {context_label}")
    return False


def _handle_captcha_if_present(page, context_label: str, school_name: str, report: RunReport) -> bool:
    """CAPTCHA가 없으면 True. 있으면: CAPTCHA_INTERACTIVE_MODE=true일 때만 사람에게 풀게
    안내하고, 풀리면 True. 그 외(감지됐지만 안 풀림/비대화형 모드)에는 자동 우회를 시도하지
    않고 수동 검토 대기열에 기록한 뒤 False를 반환한다 — 호출부는 해당 항목을 건너뛴다."""
    if not _looks_like_captcha(page):
        return True

    if CAPTCHA_INTERACTIVE_MODE:
        if _solve_captcha_interactively(page, context_label, report):
            return True

    msg = f"CAPTCHA 감지 → 자동 우회하지 않고 수동 검토 대기열로 이관: {context_label}"
    logger.warning(f"[CAPTCHA] {msg}")
    report.add("Captcha", "MANUAL_REVIEW_REQUIRED", context_label)
    _queue_for_manual_review(school_name, context_label, page.url)
    return False


def _dismiss_popups(page) -> None:
    for btn in page.locator(".layerpopup_close").all():
        try:
            btn.click(timeout=2000)
        except Exception:
            pass
    try:
        page.evaluate("document.querySelectorAll('.layerpopup').forEach(e => e.remove())")
    except Exception:
        pass


def _navigate_to_school_disclosure_board(page, school_name: str) -> None:
    """실제 브라우저(Playwright)로 확인된 흐름: '학교별 공시정보' 페이지의 #searchWord
    자동완성(POST /ei/ss/pneiss_a04_s0/getSchoolList.do)으로 학교를 검색해 선택한다.
    (참고: 홈페이지 상단의 #SEARCH_KEYWORD 검색창은 '학교명+공시항목명' 조합 전용 퀵서치라
    이 목적에는 맞지 않아 사용하지 않는다 — 실제 테스트로 확인함.)"""
    page.goto(SCHOOLINFO_DISCLOSURE_URL, timeout=30000, wait_until="networkidle")
    _dismiss_popups(page)

    page.click(SCHOOLINFO_SEARCH_INPUT_SELECTOR)
    page.type(SCHOOLINFO_SEARCH_INPUT_SELECTOR, school_name, delay=100)
    page.wait_for_selector(f"{SCHOOLINFO_SEARCH_RESULT_LIST_SELECTOR} li", timeout=10000)
    page.locator(f"{SCHOOLINFO_SEARCH_RESULT_LIST_SELECTOR} li").first.click()
    page.wait_for_timeout(800)


def _open_school_detail_popup(page, context):
    with context.expect_page(timeout=15000) as popup_info:
        page.click(SCHOOLINFO_SEARCH_BUTTON_SELECTOR)
    popup = popup_info.value
    popup.wait_for_load_state("networkidle", timeout=20000)
    _dismiss_popups(popup)
    return popup


def _find_target_document_links(popup) -> list[tuple[str, Any]]:
    """'학업성취사항' 탭 아래에 [교과별(학년별) 교수·학습 및 평가계획에 관한 사항],
    [교과별 학업성취 사항] 두 항목이 있음을 실제 화면에서 확인함. 그 중 앞의 항목을 클릭하면
    같은 패널 안에 '① 교과별 교수학습 평가계획'과 '② 학업성적관리 규정' 첨부파일이 함께 뜬다."""
    tab = popup.locator(f"text={SCHOOLINFO_ACHIEVEMENT_TAB_TEXT}").first
    if tab.count() == 0:
        return []
    tab.click()
    popup.wait_for_timeout(1000)

    matches: list[tuple[str, Any]] = []
    for a in popup.locator("ul li a").all():
        try:
            title = (a.inner_text() or "").strip()
        except Exception:
            continue
        if title and any(p.search(title) for p in TARGET_DOC_TITLE_PATTERNS):
            matches.append((title, a))
    return matches


def _download_files_in_panel(popup, category_title: str, school_name: str, report: RunReport) -> list[Path]:
    downloaded: list[Path] = []
    for link in popup.locator(SCHOOLINFO_ATTACHMENT_LINK_SELECTOR).all():
        fname = "unknown"
        try:
            fname = (link.inner_text() or "unknown").strip()
            if not _handle_captcha_if_present(popup, fname, school_name, report):
                continue
            with popup.expect_download(timeout=20000) as dl_info:
                link.click()
            download = dl_info.value
            dest = DOWNLOAD_DIR / download.suggested_filename
            download.save_as(dest)
            downloaded.append(dest)
            report.add("TrackB_Download", "SUCCESS", f"{category_title} - {fname}")
        except Exception as e:
            logger.error(f"[TrackB] 첨부파일 다운로드 실패 ({fname}): {e}")
            report.add("TrackB_Download", "FAILED", f"{fname}: {e}")
    return downloaded


def collect_attachments(school_name: str, report: RunReport) -> list[Path]:
    local_dir = os.getenv("LOCAL_SAMPLE_DOCS_DIR")
    if local_dir:
        sample_dir = Path(local_dir)
        files = [p for p in sample_dir.glob("*") if p.suffix.lower() in (".pdf", ".hwp")]
        logger.info(f"[TrackB] LOCAL_SAMPLE_DOCS_DIR 지정됨 → 로컬 샘플 {len(files)}건으로 대체")
        report.add("TrackB_Download", "LOCAL_MODE", f"{len(files)}건 (실제 웹 수집 대신 로컬 샘플 사용)")
        return files

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        msg = "playwright 미설치 → Track B(첨부파일 수집)를 건너뜁니다. `pip install playwright && playwright install chromium` 필요."
        logger.error(msg)
        report.add("TrackB_Download", "SKIPPED", msg)
        return []

    downloaded: list[Path] = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            popup = None
            try:
                _navigate_to_school_disclosure_board(page, school_name)
                if not _handle_captcha_if_present(page, "학교 검색 페이지", school_name, report):
                    return downloaded

                popup = _open_school_detail_popup(page, context)
                if not _handle_captcha_if_present(popup, "학교 상세정보 페이지", school_name, report):
                    return downloaded

                doc_links = _find_target_document_links(popup)
                if not doc_links:
                    msg = "대상 문서 카테고리(교과별 교수학습및평가계획 등)를 찾지 못했습니다. SCHOOLINFO_ACHIEVEMENT_TAB_TEXT / TARGET_DOC_TITLE_PATTERNS 확인 필요."
                    logger.warning(f"[TrackB] {msg}")
                    report.add("TrackB_Download", "EMPTY", msg)

                for title, handle in doc_links:
                    handle.click(force=True)
                    popup.wait_for_timeout(1500)
                    downloaded.extend(_download_files_in_panel(popup, title, school_name, report))
            except Exception as e:
                logger.error(f"[TrackB] 문서 수집 중 예기치 못한 오류: {e}")
                report.add("TrackB_Download", "FAILED", str(e))
            finally:
                browser.close()
    except Exception as e:
        logger.error(f"[TrackB] 브라우저 자동화 전체 실패: {e}")
        report.add("TrackB_Download", "FAILED", str(e))

    return downloaded


# ---------------------------------------------------------------------------
# Track A-웹: 교과별 학업성취 사항 (Open API에는 없고, 화면은 CAPTCHA로 보호됨 — 실측 확인)
#   CAPTCHA_INTERACTIVE_MODE=false(기본): 만나면 건너뛰고 수동 검토 대기열에 기록.
#   CAPTCHA_INTERACTIVE_MODE=true: 사람이 이미지를 보고 직접 풀 수 있게 안내.
# ---------------------------------------------------------------------------
def _scrape_html_tables_as_records(popup) -> list[dict]:
    """학교/학년마다 표 레이아웃이 달라 고정 스키마로 파싱하기 어려우므로, 표 번호와
    행 텍스트('셀 | 셀 | 셀')만 원시 형태로 남기고 정형화는 필요시 LLM에 맡긴다."""
    records: list[dict] = []
    tables = popup.locator("table").all()
    for t_idx, table in enumerate(tables, start=1):
        for row in table.locator("tr").all():
            try:
                cells = [c.inner_text().strip() for c in row.locator("td, th").all()]
            except Exception:
                continue
            if any(cells):
                records.append({"표번호": t_idx, "행": " | ".join(cells)})
    return records


def fetch_achievement_stats_via_web(school_name: str, report: RunReport) -> pd.DataFrame:
    """'교과별 학업성취 사항' 화면. Open API 카탈로그 전체를 실제로 뒤졌으나 이 데이터는
    없었고, 화면 자체가 CAPTCHA로 보호되어 있음을 실측 확인했다(alt="보안문자(CAPTCHA)").
    이 함수는 CAPTCHA를 자동으로 풀지 않는다 — CAPTCHA_INTERACTIVE_MODE=true일 때만
    사람이 직접 풀 수 있게 안내하고, 그 외에는 건너뛰고 수동 검토 대기열에 기록한다."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        msg = "playwright 미설치 → 교과별 학업성취 사항 수집을 건너뜁니다."
        logger.error(msg)
        report.add("TrackA_Web_Achievement", "SKIPPED", msg)
        return pd.DataFrame()

    records: list[dict] = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            context = browser.new_context(accept_downloads=True)
            page = context.new_page()
            try:
                _navigate_to_school_disclosure_board(page, school_name)
                if not _handle_captcha_if_present(page, "학교 검색 페이지", school_name, report):
                    return pd.DataFrame()

                popup = _open_school_detail_popup(page, context)
                if not _handle_captcha_if_present(popup, "학교 상세정보 페이지", school_name, report):
                    return pd.DataFrame()

                tab = popup.locator(f"text={SCHOOLINFO_ACHIEVEMENT_TAB_TEXT}").first
                if tab.count() == 0:
                    report.add("TrackA_Web_Achievement", "EMPTY", "학업성취사항 탭을 찾지 못함")
                    return pd.DataFrame()
                tab.click()
                popup.wait_for_timeout(1000)

                link = popup.locator("a:has-text('교과별 학업성취')").first
                if link.count() == 0:
                    report.add("TrackA_Web_Achievement", "EMPTY", "'교과별 학업성취 사항' 링크를 찾지 못함")
                    return pd.DataFrame()
                link.click(force=True)
                popup.wait_for_timeout(2000)

                if not _handle_captcha_if_present(popup, "교과별 학업성취 사항", school_name, report):
                    return pd.DataFrame()

                records = _scrape_html_tables_as_records(popup)
                if records:
                    report.add("TrackA_Web_Achievement", "SUCCESS", f"{len(records)}행 수집")
                else:
                    report.add("TrackA_Web_Achievement", "EMPTY", "표 데이터를 찾지 못함")
            except Exception as e:
                logger.error(f"[TrackA_Web_Achievement] 수집 중 예기치 못한 오류: {e}")
                report.add("TrackA_Web_Achievement", "FAILED", str(e))
            finally:
                browser.close()
    except Exception as e:
        logger.error(f"[TrackA_Web_Achievement] 브라우저 자동화 전체 실패: {e}")
        report.add("TrackA_Web_Achievement", "FAILED", str(e))

    df = pd.DataFrame(records)
    if not df.empty:
        df.insert(0, "학교명", school_name)
    return df


# ---------------------------------------------------------------------------
# 텍스트 추출: PDF (필요 시 OCR 폴백) / HWP (pyhwp -> olefile 미리보기 폴백)
# ---------------------------------------------------------------------------
def _ocr_pdf(path: Path) -> str:
    try:
        from pdf2image import convert_from_path
        import pytesseract
    except ImportError:
        logger.error(f"[OCR] pdf2image/pytesseract 미설치로 OCR 불가: {path.name}")
        return ""

    if TESSERACT_CMD:
        pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
    try:
        images = convert_from_path(str(path), dpi=300, poppler_path=POPPLER_BIN_DIR)
    except Exception as e:
        logger.error(f"[OCR] PDF→이미지 변환 실패 ({path.name}): {e}. Poppler 설치 여부 확인 필요.")
        return ""

    ocr_text = []
    for i, img in enumerate(images):
        try:
            ocr_text.append(pytesseract.image_to_string(img, lang="kor+eng"))
        except Exception as e:
            logger.error(f"[OCR] {path.name} {i + 1}페이지 OCR 실패: {e}")
    return "\n".join(ocr_text).strip()


def extract_pdf_text(path: Path) -> str:
    try:
        import pdfplumber
    except ImportError:
        logger.error(f"[텍스트추출] pdfplumber 미설치로 PDF 추출 불가: {path.name}")
        return ""

    text_parts = []
    try:
        with pdfplumber.open(path) as pdf:
            for pg in pdf.pages:
                text_parts.append(pg.extract_text() or "")
    except Exception as e:
        logger.error(f"[텍스트추출] PDF 파싱 실패 ({path.name}): {e}")
        return ""

    text = "\n".join(text_parts).strip()
    if len(text) >= MIN_TEXT_LENGTH_FOR_VALID_EXTRACTION:
        return text

    logger.warning(f"[텍스트추출] 텍스트 레이어가 거의 없음({path.name}) → 스캔본으로 추정, OCR 폴백 시도")
    return _ocr_pdf(path)


def _extract_hwp_via_pyhwp(path: Path) -> str:
    if not HWP5TXT_CMD:
        return ""
    try:
        result = subprocess.run([HWP5TXT_CMD, str(path)], capture_output=True, timeout=60, check=False)
        if result.returncode == 0 and result.stdout:
            return result.stdout.decode("utf-8", errors="ignore").strip()
        return ""
    except FileNotFoundError:
        return ""
    except Exception as e:
        logger.error(f"[텍스트추출] pyhwp(hwp5txt) 실행 실패 ({path.name}): {e}")
        return ""


def _extract_hwp_preview_via_olefile(path: Path) -> str:
    """pyhwp가 없거나 실패할 때의 폴백. HWP 내부 'PrvText'(미리보기) 스트림만 읽으므로
    문서 전체가 아닌 앞부분만 확보될 수 있음 — PoC 수준의 근사치."""
    try:
        import olefile
    except ImportError:
        logger.error(f"[텍스트추출] olefile 미설치로 HWP 미리보기 추출 불가: {path.name}")
        return ""
    try:
        if not olefile.isOleFile(str(path)):
            logger.error(f"[텍스트추출] 올바른 HWP(OLE) 파일이 아님: {path.name}")
            return ""
        ole = olefile.OleFileIO(str(path))
        if not ole.exists("PrvText"):
            logger.error(f"[텍스트추출] HWP 미리보기 스트림(PrvText) 없음: {path.name}")
            return ""
        raw = ole.openstream("PrvText").read()
        return raw.decode("utf-16-le", errors="ignore").strip()
    except Exception as e:
        logger.error(f"[텍스트추출] HWP 미리보기 추출 실패 ({path.name}): {e}")
        return ""


def _html_to_structured_text(html_path: Path) -> str:
    """hwp5html이 만든 HTML을 표 구조를 보존한 평문으로 변환한다. 표는 '셀 | 셀 | 셀'
    형태의 줄로, 나머지는 문단 텍스트로 낸다 — 표 셀 안의 지필고사/수행평가 비율 같은
    실제 데이터를 LLM이 읽을 수 있게 유지하는 것이 핵심이다(실측: hwp5txt는 이 값을
    <표> 자리표시자로 날려버린다)."""
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        logger.error("[텍스트추출] beautifulsoup4 미설치로 HTML 구조 변환 불가")
        return ""

    with open(html_path, "r", encoding="utf-8", errors="ignore") as f:
        soup = BeautifulSoup(f.read(), "html.parser")

    for table in soup.find_all("table"):
        lines = []
        for row in table.find_all("tr"):
            cells = [c.get_text(strip=True) for c in row.find_all(["td", "th"])]
            if any(cells):
                lines.append(" | ".join(cells))
        table.replace_with("\n[표]\n" + "\n".join(lines) + "\n[/표]\n")

    text = soup.get_text("\n")
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _extract_hwp_via_hwp5html(path: Path) -> str:
    if not HWP5HTML_CMD:
        return ""
    with tempfile.TemporaryDirectory() as tmp_dir:
        out_dir = Path(tmp_dir) / "out"
        try:
            result = subprocess.run(
                [HWP5HTML_CMD, str(path), "--output", str(out_dir)],
                capture_output=True,
                timeout=HWP_EXTRACTION_TIMEOUT_SEC,
                check=False,
            )
        except subprocess.TimeoutExpired:
            logger.warning(
                f"[텍스트추출] hwp5html이 {HWP_EXTRACTION_TIMEOUT_SEC}초 내 끝나지 않음 "
                f"({path.name}) → hwp5txt로 폴백"
            )
            return ""
        except Exception as e:
            logger.error(f"[텍스트추출] hwp5html 실행 실패 ({path.name}): {e}")
            return ""

        index_path = out_dir / "index.xhtml"
        if result.returncode != 0 or not index_path.exists():
            logger.warning(f"[텍스트추출] hwp5html 변환 실패 ({path.name}) → hwp5txt로 폴백")
            return ""
        return _html_to_structured_text(index_path)


def extract_hwp_text(path: Path) -> str:
    text = _extract_hwp_via_hwp5html(path)
    if text:
        return text
    logger.warning(f"[텍스트추출] hwp5html 실패/미설치 → hwp5txt(표 내용 누락 가능)로 폴백: {path.name}")
    text = _extract_hwp_via_pyhwp(path)
    if text:
        return text
    logger.warning(f"[텍스트추출] hwp5txt도 실패/미설치 → olefile 미리보기 텍스트로 폴백: {path.name}")
    return _extract_hwp_preview_via_olefile(path)


def extract_text_from_file(path: Path, report: RunReport) -> str:
    suffix = path.suffix.lower()
    try:
        if suffix == ".pdf":
            text = extract_pdf_text(path)
        elif suffix == ".hwp":
            text = extract_hwp_text(path)
        else:
            logger.warning(f"[텍스트추출] 지원하지 않는 파일 형식: {path.name}")
            report.add("Text_Extraction", "SKIPPED", f"{path.name}: 미지원 형식")
            return ""
    except Exception as e:
        logger.error(f"[텍스트추출] {path.name} 처리 중 예기치 못한 오류: {e}")
        report.add("Text_Extraction", "FAILED", f"{path.name}: {e}")
        return ""

    if text:
        report.add("Text_Extraction", "SUCCESS", f"{path.name}: {len(text)}자 추출")
    else:
        report.add("Text_Extraction", "EMPTY", f"{path.name}: 추출된 텍스트 없음")
    return text


# ---------------------------------------------------------------------------
# LLM 정형화: 비정형 문서 텍스트 -> FocusAI 스키마 JSON
#   Claude(Anthropic)와 Gemini 둘 다 지원한다 — LLM_PROVIDER 환경변수로 선택.
#   같은 스키마를 두 공급자 형식에 맞게 감싸서 재사용한다.
# ---------------------------------------------------------------------------
GRADING_SCHEME_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "schemes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "과목명": {"type": "string"},
                    "지필고사_반영비율": {"type": ["string", "null"]},
                    "수행평가_반영비율": {"type": ["string", "null"]},
                    "평가시기및기준": {"type": ["string", "null"]},
                },
                "required": ["과목명"],
            },
        }
    },
    "required": ["schemes"],
}

GRADING_SCHEME_TOOL = {
    "name": "submit_grading_schemes",
    "description": "문서에서 확인되는 과목별 평가(성적산출) 계획을 제출한다. 문서에 명시되지 않은 항목은 null로 채운다.",
    "input_schema": GRADING_SCHEME_JSON_SCHEMA,
}

SYSTEM_PROMPT = (
    "너는 한국 고등학교의 '교과별 교수학습 및 평가계획' 또는 '학업성적관리규정' 문서에서 "
    "과목별 평가 정보를 정확히 추출하는 데이터 정형화 전문가다. 표와 줄글이 섞여 있어도 "
    "문맥을 근거로 과목명, 지필고사 반영비율, 수행평가 반영비율, 평가 시기 및 기준을 찾아 "
    "submit_grading_schemes 도구로만 결과를 제출한다. 문서에서 확인할 수 없는 값은 "
    "임의로 추정하지 말고 null로 표기한다."
)


def _chunk_text(text: str, max_chars: int = 200000) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    lines = text.split("\n")
    chunks: list[str] = []
    current = ""
    for line in lines:
        if len(current) + len(line) + 1 > max_chars:
            if current:
                chunks.append(current)
            current = line
        else:
            current = f"{current}\n{line}" if current else line
    if current:
        chunks.append(current)
    return chunks


def _dedupe_schemes_by_subject(schemes: list[dict]) -> list[dict]:
    seen: dict[str, dict] = {}
    for s in schemes:
        key = (s.get("과목명") or "").strip()
        if not key:
            continue
        if key not in seen:
            seen[key] = s
        else:
            for f_name in ("지필고사_반영비율", "수행평가_반영비율", "평가시기및기준"):
                if not seen[key].get(f_name) and s.get(f_name):
                    seen[key][f_name] = s[f_name]
    return list(seen.values())


@retry(
    reraise=True,
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=2, min=2, max=20),
    retry=retry_if_exception_type(
        (anthropic.APIConnectionError, anthropic.RateLimitError, anthropic.InternalServerError)
    ),
)
def _call_claude_for_chunk(client: anthropic.Anthropic, model: str, chunk: str, source_filename: str) -> list[dict]:
    message = client.messages.create(
        model=model,
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        tools=[GRADING_SCHEME_TOOL],
        tool_choice={"type": "tool", "name": "submit_grading_schemes"},
        messages=[{"role": "user", "content": f"[출처 파일: {source_filename}]\n\n{chunk}"}],
    )
    for block in message.content:
        if block.type == "tool_use" and block.name == "submit_grading_schemes":
            return block.input.get("schemes", [])
    return []


def _call_gemini_for_chunk(client, model: str, chunk: str, source_filename: str) -> list[dict]:
    from google.genai import errors as genai_errors
    from google.genai import types as genai_types

    @retry(
        reraise=True,
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=3, min=3, max=30),
        retry=retry_if_exception_type((genai_errors.ServerError, genai_errors.ClientError)),
    )
    def _call():
        response = client.models.generate_content(
            model=model,
            contents=f"{SYSTEM_PROMPT}\n\n[출처 파일: {source_filename}]\n\n{chunk}",
            config=genai_types.GenerateContentConfig(
                response_mime_type="application/json",
                response_json_schema=GRADING_SCHEME_JSON_SCHEMA,
            ),
        )
        return json.loads(response.text).get("schemes", [])

    return _call()


def extract_grading_schemes_with_llm(text: str, source_filename: str, report: RunReport) -> list[dict]:
    if not text.strip():
        report.add("LLM_Extraction", "SKIPPED", f"{source_filename}: 추출된 텍스트 없음")
        return []

    if LLM_PROVIDER == "gemini":
        if not GEMINI_API_KEY:
            msg = "GEMINI_API_KEY 미설정 → LLM 정형화 단계를 건너뜁니다."
            logger.error(msg)
            report.add("LLM_Extraction", "SKIPPED", msg)
            return []
        try:
            from google import genai
        except ImportError:
            msg = "google-genai 미설치 → LLM 정형화 단계를 건너뜁니다. `pip install google-genai` 필요."
            logger.error(msg)
            report.add("LLM_Extraction", "SKIPPED", msg)
            return []
        client = genai.Client(api_key=GEMINI_API_KEY)
        model = GEMINI_MODEL
        call_fn = _call_gemini_for_chunk
    else:
        if not ANTHROPIC_API_KEY:
            msg = "ANTHROPIC_API_KEY 미설정 → LLM 정형화 단계를 건너뜁니다."
            logger.error(msg)
            report.add("LLM_Extraction", "SKIPPED", msg)
            return []
        client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        model = ANTHROPIC_MODEL
        call_fn = _call_claude_for_chunk

    chunks = _chunk_text(text)
    all_schemes: list[dict] = []
    for i, chunk in enumerate(chunks, start=1):
        try:
            schemes = call_fn(client, model, chunk, source_filename)
            for s in schemes:
                s["출처파일"] = source_filename
            all_schemes.extend(schemes)
        except Exception as e:
            logger.error(f"[LLM/{LLM_PROVIDER}] {source_filename} 청크 {i}/{len(chunks)} 처리 실패: {e}")
            report.add("LLM_Extraction", "FAILED", f"{source_filename} 청크{i}: {e}")

    deduped = _dedupe_schemes_by_subject(all_schemes)
    report.add("LLM_Extraction", "SUCCESS" if deduped else "EMPTY", f"{source_filename}: {len(deduped)}개 과목 추출")
    return deduped


# ---------------------------------------------------------------------------
# 병합 + 엑셀 출력
# ---------------------------------------------------------------------------
def _find_subject_column(df: pd.DataFrame) -> Optional[str]:
    for c in SUBJECT_FIELD_CANDIDATES:
        if c in df.columns:
            return c
    return None


def build_unified_dataframe(quant_df: pd.DataFrame, qual_records: list[dict], school_name: str) -> pd.DataFrame:
    qual_df = pd.DataFrame(qual_records)
    if qual_df.empty:
        qual_df = pd.DataFrame(columns=["과목명", "지필고사_반영비율", "수행평가_반영비율", "평가시기및기준", "출처파일"])

    subject_col = _find_subject_column(quant_df)
    if quant_df.empty or subject_col is None:
        merged = qual_df.copy()
        merged.insert(0, "학교명", school_name)
        return merged

    quant_df = quant_df.rename(columns={subject_col: "과목명"})
    merged = pd.merge(quant_df, qual_df, on="과목명", how="outer")
    if "학교명" not in merged.columns:
        merged.insert(0, "학교명", school_name)
    else:
        merged["학교명"] = merged["학교명"].fillna(school_name)
    return merged


def _style_workbook(path: Path) -> None:
    from openpyxl import load_workbook
    from openpyxl.styles import Font, PatternFill

    wb = load_workbook(path)
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")

    for sheet in wb.worksheets:
        for cell in sheet[1]:
            cell.font = header_font
            cell.fill = header_fill
        sheet.freeze_panes = "A2"
        for col_cells in sheet.columns:
            length = max((len(str(c.value)) if c.value is not None else 0) for c in col_cells)
            col_letter = col_cells[0].column_letter
            sheet.column_dimensions[col_letter].width = min(max(length + 2, 10), 60)
    wb.save(path)


def export_to_excel(
    unified_df: pd.DataFrame,
    quant_df: pd.DataFrame,
    qual_records: list[dict],
    achievement_df: pd.DataFrame,
    report: RunReport,
    output_path: Path,
) -> None:
    qual_df = pd.DataFrame(qual_records)
    report_df = report.to_dataframe()
    try:
        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            (unified_df if not unified_df.empty else pd.DataFrame({"안내": ["수집된 데이터가 없습니다."]})).to_excel(
                writer, sheet_name="통합_FocusAI데이터", index=False
            )
            (quant_df if not quant_df.empty else pd.DataFrame({"안내": ["Track A 데이터 없음"]})).to_excel(
                writer, sheet_name="TrackA_정량원본", index=False
            )
            (qual_df if not qual_df.empty else pd.DataFrame({"안내": ["Track B 데이터 없음"]})).to_excel(
                writer, sheet_name="TrackB_정성원본", index=False
            )
            (
                achievement_df
                if not achievement_df.empty
                else pd.DataFrame({"안내": ["교과별 학업성취사항 없음 (CAPTCHA로 막혔거나 CAPTCHA_INTERACTIVE_MODE=false)"]})
            ).to_excel(writer, sheet_name="TrackA_학업성취_원본", index=False)
            report_df.to_excel(writer, sheet_name="실행로그_예외사항", index=False)
        _style_workbook(output_path)
        logger.info(f"엑셀 저장 완료: {output_path}")
    except Exception as e:
        logger.error(f"엑셀 저장 실패: {e}")
        raise


# ---------------------------------------------------------------------------
# 메인 오케스트레이션
# ---------------------------------------------------------------------------
def main() -> None:
    logger.info("=" * 60)
    logger.info(f"FocusAI School-Info Zero-Touch Pipeline PoC 시작 - 대상: {TARGET_SCHOOL_NAME}")
    logger.info("=" * 60)
    report = RunReport()

    quant_df = pd.DataFrame()
    try:
        quant_df = fetch_quant_achievement_data(TARGET_SCHOOL_NAME, report)
    except Exception as e:
        logger.error(f"[TrackA] 예기치 못한 오류: {e}")
        report.add("TrackA_API", "FAILED", str(e))

    downloaded_files: list[Path] = []
    try:
        downloaded_files = collect_attachments(TARGET_SCHOOL_NAME, report)
    except Exception as e:
        logger.error(f"[TrackB] 예기치 못한 오류: {e}")
        report.add("TrackB_Download", "FAILED", str(e))

    achievement_df = pd.DataFrame()
    try:
        achievement_df = fetch_achievement_stats_via_web(TARGET_SCHOOL_NAME, report)
    except Exception as e:
        logger.error(f"[TrackA_Web_Achievement] 예기치 못한 오류: {e}")
        report.add("TrackA_Web_Achievement", "FAILED", str(e))

    all_schemes: list[dict] = []
    for path in downloaded_files:
        try:
            text = extract_text_from_file(path, report)
            schemes = extract_grading_schemes_with_llm(text, path.name, report)
            all_schemes.extend(schemes)
        except Exception as e:
            logger.error(f"[문서처리] {path.name} 처리 중 예기치 못한 오류: {e}")
            report.add("Document_Processing", "FAILED", f"{path.name}: {e}")

    try:
        unified_df = build_unified_dataframe(quant_df, all_schemes, TARGET_SCHOOL_NAME)
    except Exception as e:
        logger.error(f"[병합] 데이터 병합 실패: {e}")
        report.add("Merge", "FAILED", str(e))
        unified_df = pd.DataFrame()

    export_to_excel(unified_df, quant_df, all_schemes, achievement_df, report, OUTPUT_XLSX_PATH)

    success = sum(1 for e in report.entries if e["상태"] == "SUCCESS")
    failed = sum(1 for e in report.entries if e["상태"] in ("FAILED", "RATE_LIMITED"))
    manual = sum(1 for e in report.entries if e["상태"] == "MANUAL_REVIEW_REQUIRED")
    logger.info(f"실행 완료 - 성공 {success} / 실패 {failed} / 수동검토대기 {manual}")
    logger.info(f"결과 파일: {OUTPUT_XLSX_PATH.resolve()}")


if __name__ == "__main__":
    main()
