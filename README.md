# FL Studio Agent · v0.1 개발판

한국어 요청을 GPT 또는 Claude로 해석하고 로컬 MCP 브리지로 FL Studio를 조작하는 Python CLI입니다. 현재 한 번에 한 피아노롤에 노트 추가, 30~300 BPM 설정, 재생 및 정지를 지원합니다. VST3/AU 채팅 UI와 프로젝트 읽기, 자동 믹싱은 후속 개발 대상입니다.

## 미리보기

Python 3.12에서 저장소 루트로 이동합니다.

```sh
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS에서는 위 줄 대신 다음 명령 실행
# source .venv/bin/activate
python -m pip install -r requirements.txt
python agent.py --demo
python -m unittest -v
```

데모는 키나 FL Studio 없이 95 BPM, 4/4박자 Fm9 → Dbmaj7 → Abmaj7 → Eb9를 4마디로 미리 보여줍니다. 출력 시간 단위는 마디이며 MIDI 60은 가운데 도입니다.

## 자연어 사용

사용할 공급자의 OPENAI_API_KEY 또는 ANTHROPIC_API_KEY를 환경 변수로 설정합니다. MODEL_ID는 해당 계정에서 사용할 수 있는 실제 모델명으로 바꾸세요. OpenAI는 Chat Completions JSON 모드를 지원하는 모델이 필요합니다. 미리보기에서도 프롬프트와 스키마가 선택한 API로 전송되고 비용이 발생할 수 있습니다. 프로젝트 파일과 오디오는 전송하지 않습니다.

```sh
python agent.py --provider openai --model MODEL_ID "95 BPM으로 F minor R&B 피아노 4마디 만들어줘"
python agent.py --provider anthropic --model MODEL_ID "C장조로 2마디 멜로디를 만들어줘"
```

## FL Studio 연결

1. [rosasynthesiz/flstudio-mcp](https://github.com/rosasynthesiz/flstudio-mcp) 2.0.0 소스의 도구 규격을 기준으로 구현했습니다. 해당 프로젝트 설치 안내에 따라 FL Studio 2025 이상에서 컨트롤러를 구성하세요. Windows는 loopMIDI, macOS는 노트 입력 시 손쉬운 사용 권한이 필요합니다. 브리지는 별도 설치입니다.
2. 브리지의 fl-studio-mcp doctor로 연결을 확인하세요. 빈 테스트 프로젝트에 악기를 열고 피아노롤의 Tools > Scripting > MCP에서 MCP Apply를 한 번 실행하세요.
3. 아래 명령으로 실행하고 출력과 대상 창을 확인한 뒤 APPLY를 입력하세요. 브리지가 PATH에 없다면 --bridge 뒤에 실행 파일의 절대 경로를 지정하세요.

```sh
python agent.py --demo --apply
```

자연어 명령에도 --apply를 붙일 수 있습니다. 호출마다 새 계획이 생성되므로 같은 문장이라도 결과가 달라질 수 있습니다. 노트는 항상 0마디 기준으로 더해져 기존 노트와 겹칠 수 있습니다. 템포는 프로젝트 전체에 적용됩니다. 도중에 오류가 나면 앞선 변경은 남을 수 있습니다. 복사본에서 테스트하고 재시도 전에 상태를 확인하세요.

## 개발 범위

Zierax/fl-studio-mcp도 비교했으며 현재는 명시적인 append 모드와 마디 단위 입력을 지원하는 rosasynthesiz 브리지만 연결합니다. 외부 코드 복사 없이 MCP 클라이언트로 연동합니다. CI는 모의 API와 로컬 테스트 서버로 검증합니다. 실제 FL Studio 및 유료 API 검증은 별도입니다.
