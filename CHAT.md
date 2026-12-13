# 채팅에서 FL Studio 제어하기

ChatGPT 또는 Claude가 사용자의 말을 도구 인자로 변환한다. 서버가 모델 API를 별도로 호출하지 않는다. 서버 하나가 실행 중인 기기 한 대와 로컬 사용자 한 명을 담당한다. 다른 기기에서는 별도의 연결을 사용한다.

## 시작

Python 3.12로 저장소에서 `python install.py`를 실행한다. macOS에서는 `python3`를 사용할 수 있다. 이후 아래의 PYTHON 자리에 Windows는 `.venv\Scripts\python.exe`, macOS는 `.venv/bin/python`을 넣는다.

- `PYTHON fl_chat.py --call fl_status "{}"`로 연결 상태를 조회한다. bridge_installed는 브리지 파일 유무, fl_ready는 실제 READY 신호, live_enabled는 이 프로세스의 적용 옵션이다.
- Claude Desktop 등 stdio 클라이언트의 mcpServers에 아래와 같이 실제 절대 경로를 넣는다. Windows JSON에서는 역슬래시를 두 번 쓴다.

```json
{"mcpServers":{"fl-studio":{"command":"/absolute/path/.venv/bin/python","args":["/absolute/path/fl_chat.py"]}}}
```

- 원격 MCP를 쓸 때는 기기별로 충분히 긴 무작위 비밀값을 FL_CHAT_TOKEN 환경 변수에 안전하게 지정한다. 토큰을 채팅이나 저장소에 넣지 않는다. `PYTHON fl_chat.py --http`는 127.0.0.1:8765/mcp에만 바인딩하며 Bearer 인증이 필요하다. HTTPS 프록시 또는 지원되는 터널에서 로컬 Host 헤더로 전달하고 클라이언트에도 Bearer 인증을 설정한다. 인터넷에 로컬 포트를 직접 노출하지 않는다. 웹에서 localhost 주소만으로 연결할 수 없다. OAuth 전용 클라이언트에는 별도 인증 계층이 필요하다.
- 이미 Remote MCP Commander를 연결했다면 원격 기기의 실행 도구에서 `["python3","/absolute/path/fl_chat.py","--call","fl_status","{}"]`처럼 배열로 호출할 수 있다. 해당 Python에서 requirements.txt 의존성을 불러올 수 있어야 한다. 서버를 상시 공개하지 않아도 된다. 정책상 허용된 실행만 사용한다.
- FL Studio 내부의 조회와 적용은 [브리지 설정](README.md)의 설치, 컨트롤러 및 MIDI 포트 설정이 필요하다. Windows에서는 FL과 같은 Windows 사용자 세션의 실행 환경을 사용한다. WSL에서 MIDI를 생성할 수 있어도 Windows FL 브리지가 자동 연결되지는 않는다.

## 대화 예시

| 요청 | 도구 | 인자 예시 |
|---|---|---|
| F단조 알앤비 8마디 전체 편곡 | fl_compose | `{"changes":{"style":"rnb","bpm":95,"bars":8,"key":"F","scale":"minor","arranged":true}}` |
| 3~4마디 베이스만 빼줘 | fl_compose | `{"base":"이전 revision","changes":{"regions":[{"part":"bass","start":3,"end":4,"enabled":false}]}}` |
| 첫 마디 멜로디 보여줘 | fl_read_notes | `{"revision":"revision","part":"melody","first":1,"last":1}` |
| 첫 마디 멜로디를 한 음으로 교체 | fl_edit_notes | `{"base":"revision","part":"melody","first":1,"last":1,"notes":[{"start":0,"length":0.25,"pitch":65,"velocity":88}]}` |
| 들어볼 WAV 만들어줘 | fl_export | `{"revision":"revision"}` |
| 현재 FL 상태 | fl_get_project | `{}` |
| 피아노 파트 입력 미리보기 | fl_write_notes | `{"revision":"revision","part":"piano"}` |
| 템포, 재생, 정지 중 하나 | fl_preview | `{"plan":{"bpm":95}}` 또는 `{"plan":{"transport":"play"}}` 또는 `{"plan":{"transport":"stop"}}` |
| 믹서 2번 볼륨 조절 | fl_preview | `{"plan":{"mix":[{"target":"mixer","index":2,"volume":0.6}]}}` |
| 브리지의 마지막 변경 되돌리기 미리보기 | fl_preview | `{"plan":"undo"}` |
| 확인한 변경 적용 | fl_apply | `{"ticket":"미리보기 ticket"}` |

MIDI와 악보, 미리듣기는 서버 소스 옆 .chat-data의 새 revision 폴더에 남는다. 이전 revision으로 돌아가거나 그 버전에서 다시 분기할 수 있다. 수동 입력한 음표는 fl_edit_notes로 계속 수정한다. 첫 마디는 1, 음표 시작 위치는 곡 처음부터 0 기준 마디 단위다. fl_export는 최대 60초의 자체 합성음이다. 결과 경로는 기기 로컬 경로다.

## 실제 변경

실제 변경은 기본 비활성이다. 복사한 테스트 프로젝트를 사용하고 서버 시작 시 또는 해당 --call 실행 시 --enable-live를 지정한다. 미리보기와 적용 모두 같은 기기에서 실행한다. fl_preview는 한 번에 한 동작만 받고 fl_write_notes는 열린 피아노롤에 한 파트만 추가한다. 악기와 패턴은 사람이 확인한다. 스텝 그리드는 16스텝을 교체한다. undo는 다른 클라이언트의 변경을 되돌릴 수도 있다.

미리보기 내용을 사용자에게 보여주고 대상과 변경을 확인한 뒤에만 fl_apply를 호출한다. 티켓은 120초간 유효하며 한 번만 소비된다. 상태가 달라지면 새 미리보기가 필요하다. 상태 재조회와 실제 변경은 원자적이지 않으며 열린 창을 완전히 식별할 수 없다. 브리지 응답 후 값을 다시 확인한다. 실패 시 자동 재시도하지 않는다. 토큰 보유자는 미리보기와 적용 모두 호출할 수 있으므로 이 서버를 여러 사용자가 공유하지 않는다.
