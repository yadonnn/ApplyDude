# AI 웹 자동 분석기 (미완성)

웹 페이지를 자동으로 분석해, 상호작용 가능한 요소를 이미지와 JSON으로 저장하는 도구입니다.

## 주요 기능

- Playwright 기반 브라우저 자동 실행
- DOM 분석 스크립트 주입 후 클릭/입력 가능한 요소 탐색
- 바운딩 박스 시각화 이미지 생성
- 스크롤 페이지 분할 캡처 후 이미지 병합
- 요소 메타데이터 JSON 저장

## 기술 스택

- Python 3.10+
- Playwright
- Pillow
- PyYAML

## 프로젝트 구조

```text
ApplyDude/
├─ main.py
├─ config.yaml
├─ requirements.txt
├─ core/
│  ├─ browser_handler.py
│  ├─ dom_handler.py
│  └─ image_processor.py
├─ js/
│  ├─ domUtils.js
│  └─ boundingBox.js
└─ utils/
   └─ config_loader.py
```

## 디렉토리 워크플로우

```mermaid
sequenceDiagram
autonumber

participant Browser
participant Injector as Inject dom_inject.js<br/>(Scraper)
participant WebEye as imag.py<br/>(Python/Handler)

Note over Browser: 1. 초기화 및 스크립트 주입 (Initialization)
WebEye->>Browser: Inject dom_inject.js

rect rgb(240, 248, 255)
Note over Browser: 2. 실시간 동적 요소 분석 (Real-time Analysis)
WebEye->>Injector: "상호작용 가능한 요소들만 줘" (Request Interactables)

Injector->>Browser: DOM 스캔 (Computed Styles, Visibility 확인)
Browser-->>Injector: Raw DOM Elements 반환

Injector->>Injector: 필터링 (접근성 트리 생성)
Injector-->>WebEye: 단순화된 Element Tree (JSON) 반환

WebEye->>Browser: 스크린샷 캡처 (Vision Data)
Browser-->>WebEye: 스크린샷 이미지 반환

WebEye -->> WebEye: 스크린샷 매핑 시각화 저장
end
```

## 설치

```bash
pip install -r requirements.txt
playwright install
```

## 실행

```bash
python main.py
```

### 인터랙티브 키

- `Enter`: 현재 페이지 분석 실행
- `t`: 다음 탭으로 전환
- `Ctrl+C`: 종료

## 출력 결과

- `output/tagged_HHMMSS.png`: 바운딩 박스가 그려진 이미지
- `output/elements_HHMMSS.json`: 요소 메타데이터

## 설정

`config.yaml`에서 아래 항목을 주로 수정합니다.

- `browser.target_url`
- `browser.headless`
- `browser.viewport`
- `scraper.output_dir`
- `scraper.max_screenshots`

## 라이선스

AGPL-3.0
