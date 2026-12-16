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

## FL Studio 프로그램을 직접 실행하는 방법

FL Studio가 설치된 컴퓨터에서 이 브랜치의 소스를 준비하고 기본 사용자 권한으로 실행한다. 실제 프로젝트를 바꾸기 전에 작업을 저장하고 테스트용 복사본을 사용한다. 창 제어에는 FL MIDI 브리지가 필요하지 않다.

1. Windows에서는 Python 3.11 이상이 있는 상태에서 Start-Windows.cmd를 두 번 클릭한다. D 드라이브의 FL-Studio 폴더 또는 Program Files의 Image-Line 설치를 찾는다. macOS에서는 터미널에서 저장소의 Start-Mac.command를 실행한다. 응용 프로그램 폴더의 FL Studio를 찾는다. 실행 및 프로세스 감지는 표준 라이브러리만 사용한다.
2. 처음에 FL 프로세스를 찾지 못하면 FL Studio를 한 번 실행한다. 이미 실행 중인 경우에는 그대로 둔다. FL이 어떤 프로젝트를 열지는 FL 시작 설정에 달려 있다. 프로세스가 보여도 프로젝트 로딩이나 MIDI 브리지 연결까지 보장되지는 않는다.
3. 실행 창을 유지한다. macOS 창 제어에는 같은 Python 환경에 pyobjc-framework-Quartz, pyobjc-framework-Cocoa가 필요하다. 화면 기록과 손쉬운 사용 권한은 해당 작업이 필요할 때만 직접 설정한다. 일부 화면은 캡처가 되지 않거나 키 이벤트를 받지 않을 수 있다.
4. 같은 소스 폴더의 fl_chat.py를 --enable-desktop 옵션과 함께 실행한다. Windows에서 실행 창을 열고 WSL에서 채팅을 쓰는 경우 두 프로그램이 같은 Windows 폴더를 봐야 한다. WSL에서 실행 창을 시작하지 않는다. 설정 전환 없이 fl_desktop_status로 상태를 확인할 수 있다.
5. fl_desktop_request로 한 동작을 요청한다. 로컬 실행 창에서 내용을 확인한 뒤 이번 요청에만 YES를 입력하고 Windows는 20초, macOS는 3초 안에 FL Studio 본창을 선택한다. Windows는 같은 창이 연속 4회 확인돼야 진행한다. FL 실행 경로가 다르면 unknown_fl_location, 다른 앱이 선택된 경우 other_window가 표시된다. 나머지 입력은 거절로 처리한다. 승인 대기 시간은 90초다. fl_desktop_result에 request 값을 넣어 결과를 확인한다. 응답이 없으면 자동으로 반복하지 않는다.
6. Ctrl+C로 실행 창을 종료하면 연결이 끊긴다. 실행 중인 FL은 종료하지 않는다. 네트워크 포트나 자동 시작 항목을 만들지 않는다.

| action | 동작 |
|---|---|
| launch | FL 프로세스가 없을 때 재실행 |
| playlist, rack, piano, mixer | F5, F6, F7, F9 키로 창 전환 |
| space | 재생 또는 정지 전환 |
| capture | 선택한 FL 창 한 장 캡처 및 채팅 공유 |
| click, drag | 승인한 캡처의 frame과 0 이상 1 미만으로 정규화한 points 좌표 2개 또는 4개 사용 |

일부 FL 대화상자와 별도 플러그인 창은 입력 대상이 다르다. 선택한 창을 직접 확인한다. 클릭과 드래그는 120초 안에 창과 위치가 일치하는 최근 프레임으로 한 번만 시도한다. input_sent는 입력 전달만 뜻한다. 실제 결과는 새 캡처나 브리지 상태로 별도 확인한다.

캡처 시 프로젝트명, 플러그인 설정 등 창에 보이는 내용이 공유될 수 있다. fl_desktop_image는 승인된 frame에 한해 10분간 PNG를 반환한다. --call에서는 offset 바이트부터 최대 24576바이트씩 Base64로 읽고 전체 SHA-256을 확인한다. 시간 만료 후에도 로컬 .chat-desktop 폴더에 캡처와 기록이 남는다. 종료 후 필요 없는 파일을 직접 정리할 수 있다. 공유 PC의 공용 폴더에서는 실행하지 않는다.

## 피아노롤 스크립트로 음표 넣기

브리지 없이도 `fl_piano_script`로 한 파트를 FL Studio용 파일로 내보낼 수 있다. 인자 `{}`는 Fm9 → D♭maj7 → A♭maj7 → E♭9 4마디 데모다. 작곡 결과를 쓰려면 같은 기기와 같은 작업 폴더에서 만든 `{"revision":"발급된 ID","part":"piano"}`를 전달한다. 한 번에 최대 512개 음표를 지원한다.

- MCP에서는 새 초안 폴더에만 내보낸다. 반환된 파일을 FL Studio 사용자 데이터의 `Settings/Piano roll scripts`에 새 이름으로 복사한다.
- 사용자가 설치를 요청하면 로컬에서 `PYTHON fl_chat.py --install-piano-script --call fl_piano_script "{}"`를 사용할 수 있다. Windows와 macOS의 기본 문서 폴더를 지원한다. WSL은 Windows 사용자 Downloads 바로 아래의 저장소에서 실행한다. 폴더가 없거나 파일명이 중복되면 중단한다.
- 피아노 악기와 빈 패턴을 선택하고 4/4 피아노롤의 Scripts 메뉴에서 FL Chat을 연다. Preview notes를 켜고 위치와 음표를 확인한다. Accept로 적용하거나 Cancel로 취소한다. 프로젝트의 템포와 악기는 그대로 유지된다.

## Windows에서 소리가 나지 않을 때

FL Studio에서 테스트 패턴을 재생한 상태로 저장소의 `Check-Audio-Windows.cmd`를 실행한다. 5초 후 Windows 기본 멀티미디어 출력과 확인된 FL Studio 프로세스의 세션만 검사한다. FL Studio 창에 포커스를 돌려 두면 백그라운드에서 오디오가 중단되는 경우를 피할 수 있다. 소리나 화면을 녹화하지 않고 장치와 프로젝트 설정을 유지한다. 진단은 Windows Python으로 실행되며 별도 패키지가 필요 없다.

`fl_desktop_status`는 같은 폴더에서 실행한 최근 5분 이내의 결과를 `windows_audio_check`로 반환한다. 표시 기한이 지나도 로컬 .chat-desktop/audio.json에는 마지막 판정과 시각이 남는다. 연결 프로그램을 닫은 상태에서도 진단할 수 있다.

- `muted_or_zero`이면 해당 출력 또는 앱의 Windows 볼륨 믹서를 확인한다.
- `signal`이면 FL 세션에서 신호를 감지했다. 실제 청취 여부는 출력 장치와 스피커에서 확인한다.
- `no_signal_observed`이면 측정한 3초 동안 신호를 감지하지 못했다. PAT 모드, 선택 패턴, 악기와 믹서 경로를 확인한다.
- `unobserved`, `meter_unavailable`, `unavailable`은 측정 불가다. ASIO 전용 드라이버나 다른 장치로 출력하면 Windows 기본 장치 측정에서 누락될 수 있다.

## 불러온 악기 선택과 파트 재생

GPT와 Claude에서 `fl_select_instrument`로 채널 선택만 미리 보거나, 선택과 파트 추가 및 재생을 함께 미리 볼 수 있다. FL Studio와 같은 Windows 또는 macOS 환경에서 브리지를 설정하고 `--enable-live`를 켠다. WSL에서 MIDI 파일만 생성한 상태라면 Windows FL Studio 브리지 연결이 따로 필요하다.

1. 복사본 프로젝트에서 FL Keys를 불러온다. 재생과 녹음을 멈추고 4/4 빈 패턴을 선택한다. 음표를 넣을 때는 피아노롤을 열고 이번 세션에서 브리지의 MCP Apply를 한 번 실행해 마지막 스크립트로 유지한다. 재생까지 요청하려면 PAT 모드를 확인한다.
2. `fl_get_project`에서 채널 이름과 번호 `i`를 확인한다. `fl_select_instrument`에 `{"name":"FL Keys"}`를 보내면 선택만 미리 본다. 같은 이름이 여러 개거나 채널명을 변경했다면 실제 번호를 `{"name":"FL Keys","channel":2}`처럼 지정한다. 브리지가 반환한 실제 악기 이름도 일치해야 한다.
3. 작곡한 파트를 넣고 들으려면 같은 서버의 `fl_compose`가 반환한 ID로 `fl_select_instrument`에 `{"name":"FL Keys","revision":"발급된 ID","part":"piano","play":true}`를 전달한다. 재생 기본값은 꺼짐이다. 기존 음표에 추가하므로 빈 패턴인지 직접 확인한다. 템포, PAT/SONG 모드, 음소거 설정은 바뀌지 않는다.
4. 프로젝트, 패턴, 채널, 음표 수와 재생 여부를 사용자와 확인하고 승인된 경우에만 `fl_apply`에 해당 티켓을 한 번 전달한다. 채널 전환 뒤 피아노롤 전환을 확인하지 못하면 음표 입력을 중단한다. 중단 전의 채널 선택이나 입력은 유지될 수 있으므로 자동 재시도하지 않는다.
5. `selected`는 채널 선택 확인, `notes_triggered`는 입력 단축키 전송, `playback_started`는 재생 상태 재조회 결과다. `master_peak_db`는 재생 직후 Master 측정값이다. 브리지에서 실제 음표 삽입과 해당 악기만의 소리를 확인할 수 없으므로 `notes_verified`는 false다. 상태 조회와 변경 사이에 다른 조작을 하지 않는다.

악기 자동 선택은 현재 Channel Rack에 있는 악기를 대상으로 한다. 새 플러그인을 불러오거나 닫힌 피아노롤에 임의로 입력하지 않는다.

## WSL에서 만든 피아노 파트를 Windows에서 실행하기

Windows 다운로드 폴더의 같은 체크아웃을 양쪽에서 사용한다. WSL에서 `fl_compose`로 만든 초안을 `fl_stage_windows_keys`에 `{"revision":"발급된 ID","play":true}`로 전달한다. 대기 중인 곡은 하나만 허용한다. 기본값은 재생 꺼짐이다. 이 단계에서는 FL Studio를 변경하지 않는다.

1. Windows에서 작업을 저장하고 첫 설치 때는 FL Studio를 닫는다. [loopMIDI](https://www.tobias-erichsen.de/software/loopmidi.html)에 `FLStudioMCP RX`, `FLStudioMCP TX`를 만들고 앱을 켜 둔다.
2. Windows에서 `Run-FL-Keys.cmd`를 실행한다. 첫 실행 시 Python과 Git으로 .venv와 고정 버전 브리지를 설치한다. Enter를 누르면 사용자 Settings 폴더에 컨트롤러와 빈 MCP Apply 스크립트가 추가된다. 다른 내용의 기존 파일은 덮어쓰지 않는다. 대기곡을 취소하려면 첫 질문에서 CANCEL을 입력한다.
3. FL Studio를 열고 Options > MIDI settings에서 입력 RX의 Enable을 켜고 Controller type을 FLStudioMCP로 지정한다. 출력 TX와 같은 포트 번호를 설정한다. 콘솔에서 Enter로 진단한다.
4. READY가 나오면 복사본에서 FL Keys 하나와 빈 4/4 패턴을 고른다. PAT 모드로 놓고 재생과 녹음을 중지한다. FL Keys 피아노롤을 열고 렌치 메뉴에서 MCP Apply를 이번 세션에 한 번 실행한다. 미리보기 후 표시된 대상이 맞을 때만 YES를 입력하고 5초 안에 피아노롤로 돌아간다. 템포는 기존 값을 유지한다.
5. `fl_desktop_status`의 `windows_keys`에서 최근 30분간 해당 revision의 실행 단계와 Master 측정값을 확인한다. 실제 음표 삽입과 청취 여부는 별도로 확인한다. 중단된 변경은 자동으로 다시 적용하지 않는다.

### Windows MIDI 연결만 진단하기

설치 후 FL Studio와 loopMIDI를 켜고 `Check-MIDI-Windows.cmd`를 실행한다. 준비 중인 곡이 없어도 된다. 브리지의 `doctor`가 연결을 확인하고, 하트비트가 없으면 기본 TX와 RX 입력을 4초간 수신한다. 변경 명령을 보내거나 곡을 적용하지 않는다. 검사 시각과 단계별 결과는 `.chat-data/midi-*.json`에 저장한다. MIDI 원문과 다른 장치 이름은 기록하지 않는다.

- `TX_NO_SYSEX`가 나오면 FL Studio의 Options → Enable MIDI remote control과 View → Script output을 확인한다. Interpreter 탭만 있으면 RX의 컨트롤러가 실제 로드되는지 확인한다. FLStudioMCP 탭이 있다면 초기화 오류를 확인하고 필요하면 Reload script로 다시 로드한다.
- `HEARTBEAT_ON_RX`가 나오면 출력 포트 지정이 뒤바뀌었는지 확인한다. 입력 RX와 출력 TX가 같은 번호여야 한다.
- `TX_UNAVAILABLE`이면 TX의 missing, ambiguous, open_failed 값을 구분한다. `TX_SYSEX_WITHOUT_HEARTBEAT`는 신호는 왔지만 하트비트를 인식하지 못한 경우다.
- `TX_HEARTBEAT_AFTER_CHECK`는 별도 수신 검사에서만 하트비트를 확인한 경우다. `PING_FAILED`나 `PING_TIMEOUT`이면 하트비트 수신 후 왕복 확인이 실패했다. FL의 대화상자를 닫고 RX 입력 경로를 점검한다.
- `READY`는 왕복 통신 확인 결과다. 음표 입력과 오디오 출력은 별도 단계다.
