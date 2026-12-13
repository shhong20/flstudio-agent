# Studio Agent 1.0.0-rc.1

**[ChatGPT · Claude에서 사용하기](CHAT.md)** — 소스에서 실행하는 MCP 서버와 원격 단일 호출을 지원합니다. 아래 RC1 설치본에는 새 서버가 포함되지 않습니다.

Windows x64와 macOS용 JUCE VST3 및 독립 실행 앱입니다. 정식 출시 전 검증용 빌드이며 코드 서명과 macOS 공증을 마치지 않았습니다. FL Studio 및 실모델 종단 테스트는 별도입니다.

## 빠른 설치

1. [최신 패키지](https://github.com/shhong20/flstudio-agent/actions/workflows/vst.yml)에서 운영체제별 ZIP을 내려받습니다. SHA256SUMS는 내부 StudioAgent.tar.gz의 체크섬입니다.
2. FL Studio와 기존 앱을 종료합니다. ZIP과 내부 tar.gz를 모두 풀고 worker, Standalone, Studio Agent.vst3 폴더가 함께 있는지 확인합니다.
3. Windows는 Install.cmd, macOS는 Install.command를 실행합니다. 기본 앱은 별도 Python이나 pip가 필요 없습니다. 운영체제가 실행을 차단하면 보안 설정을 해제하지 마세요.
4. Windows의 %LOCALAPPDATA%/Programs/Studio Agent 또는 macOS의 ~/Applications에서 독립 앱을 실행합니다. VST3 설치 위치는 Windows의 %LOCALAPPDATA%/Programs/Common/VST3 또는 macOS의 ~/Library/Audio/Plug-Ins/VST3입니다.
5. offline을 선택한 뒤 '95 BPM F minor R&B 8마디 전체 편곡'을 입력하고 작곡을 누르세요. 미리듣기와 파일 버튼을 확인하세요. 오른쪽의 EN 또는 한국어 버튼으로 주요 컨트롤의 언어를 바꿀 수 있습니다. 일부 로그와 모델 출력은 영어로 표시됩니다.

## 복구와 데이터

피아노롤에서 편집을 마치고 마우스를 놓으면 세션 폴더에 autosave.studio를 기록합니다. 같은 세션에서 복구를 누르거나 열기로 파일을 선택하세요. 편집 저장 또는 취소 후 임시본은 제거됩니다. 열 수 없는 중복 노트나 빈 악보는 마지막으로 저장한 정상 버전을 사용하세요. 임시본은 FL 프로젝트를 복원하지 않습니다.

사용자 홈의 .flstudio-agent에 실행부(worker), 기록과 악보(sessions), 임시 입력과 출력(inbox)이 저장됩니다. 채팅은 평문이므로 API 키는 키 설정 창에만 입력하세요. 업데이트는 인접한 .previous-*.bak에 기존 설치를 남기며 설치 중 파일 교체 오류가 발생하면 이전 파일로 복구를 시도합니다.

## 선택 기능과 검증 범위

OpenAI와 Anthropic의 도구 호출 모델을 사용하려면 API 키와 모델 ID가 필요합니다. 유료 호출이 발생합니다. Ollama는 별도 설치된 로컬 서버를 사용합니다. FL tempo 및 믹싱 적용에는 선택적 브리지가 필요합니다. 이 경우에만 Python 3.12와 Git을 준비하고 패키지 폴더에서 python setup_studio.py --runtime-only --setup-fl을 실행하세요. Windows는 하단의 loopMIDI 설정도 필요합니다.

작곡 테스트는 빈 프로젝트에서 진행하세요. 설치 후 오프라인 편곡, 수정, 복원, WAV 출력, 실제 FL Studio 재검색 및 피아노롤 가져오기를 확인합니다. 각 모델에서 동일한 요청과 구간 편집을 실행해 음표와 BPM을 확인하고, 테스트 믹서 슬롯의 변경과 실행 취소를 검증합니다. 호스트 자동 테스트는 FL Studio 직접 검증을 대체하지 않습니다.

## 배포 전 확인

- 저장소의 공개 여부와 별개로 소스 라이선스를 임의 지정하지 않았습니다. [JUCE 8 라이선스](https://juce.com/get-juce/) 및 선택한 배포 조건, 제3자 고지 사항과 VST3 SDK 조건을 확인하세요.
- worker/NOTICES에 패키지 목록과 수집 가능한 라이선스 문서를 포함합니다. 이 목록은 빌드 환경 인벤토리입니다. 배포물별 권리와 고지의 완전한 확인은 남아 있습니다.
- 아래 개발 이력의 Python 설치 절차는 소스 실행 또는 과거 버전용입니다. RC 패키지 설치는 상단 절차가 우선입니다.


## v0.9 피아노롤 편집과 프로젝트 파일

Python 3.12를 설치한 후 FL Studio와 기존 앱을 종료하세요. GitHub Actions ZIP과 내부 tar.gz를 풀고 Install.cmd 또는 Install.command를 실행하세요. 독립 앱도 Windows의 %LOCALAPPDATA%/Programs/Studio Agent 또는 macOS의 ~/Applications에 설치됩니다. VST3를 쓰려면 설치 완료 후 FL Studio에서 플러그인을 다시 검색하세요.

1. Compose로 곡을 만들거나 Open에서 .studio 파일을 선택하세요. 아래 4개 트랙의 타임라인을 클릭하면 해당 악기와 4마디 구간으로 이동합니다. 피아노롤 왼쪽 숫자는 MIDI 음높이입니다.
2. 악기 메뉴로 편집 대상을 고르고 좌우 버튼으로 4마디씩, ±12로 한 옥타브씩 이동합니다. 빈칸을 누르면 16분음표가 생깁니다. 음표를 끌면 위치와 음높이가 바뀌며 Shift를 누르고 가로로 끌면 길이가 바뀝니다. 우클릭하면 삭제됩니다.
3. Save edit로 새 버전의 MIDI와 미리듣기를 만들고 Preview로 확인하세요. 같은 파트에서 같은 음높이가 겹치면 저장을 중단합니다. Revert는 저장하지 않은 내용을 취소합니다. 편집 창을 닫기 전에 저장하세요.
4. File은 현재 버전의 .studio 파일 위치를 엽니다. 이 파일을 복사해 다른 컴퓨터에서도 Open으로 불러올 수 있습니다. 편곡 설정과 네 파트의 음표, 세기, 길이를 포함합니다. 대화, API 키, FL의 악기 음색과 믹서 설정은 포함하지 않습니다. 새 Compose는 편곡 설정을 바탕으로 음표를 다시 생성합니다. 수동 편집본은 해당 버전의 Restore 또는 Open으로 돌아갈 수 있습니다.
5. 입력 파형과 로그 주파수 스펙트럼은 왼쪽 입력의 최근 1,024개 샘플을 사용합니다. 자동 믹스는 저장한 MIDI를 사용하며 출력은 여전히 최대 60초입니다.

### 레퍼런스와 마스터링

Ref WAV를 선택하고 Auto mix 또는 Capture 5s를 실행하세요. 레퍼런스 첫 10초에서 템포와 장단조, 주요 3화음을 추정합니다. 입력이 너무 짧거나 리듬과 화음이 불분명하면 물음표가 표시될 수 있습니다. 반속·배속 및 상대조 오차가 가능합니다.

기본 목표는 -14 LUFS이며 레퍼런스가 있으면 해당 통합 음량을 -20에서 -12 LUFS 사이로 제한합니다. 전체 이득은 최대 +12 dB이며 4배 오버샘플링 피크 추정값이 -1.2 dBTP를 넘지 않도록 우선 제한합니다. 목표보다 조용해질 수 있습니다. 방송 규격 인증 계측기는 아닙니다.

## v0.8 설치와 사용

Python 3.12와 Tk를 준비하고 FL Studio를 닫은 뒤 [패키지](https://github.com/shhong20/flstudio-agent/actions/workflows/vst.yml)의 ZIP과 내부 tar.gz를 모두 푸세요. Windows는 Install.cmd, macOS는 Install.command로 설치합니다. 설치 후 같은 압축 해제 폴더의 Standalone 안에 있는 Studio Agent.exe 또는 Studio Agent.app을 실행할 수 있습니다. 독립 앱은 FL 없이 오프라인 작곡과 WAV 내보내기를 지원합니다. 믹서 제어는 실행 중인 FL과 별도 브리지가 필요합니다. 설치 시 python setup_studio.py --setup-fl을 사용하고 아래 포트 설정을 확인하세요.

### 채팅 믹싱

Compose는 기존 작곡 명령입니다. 아래처럼 한 가지 믹싱 요청을 입력하고 Mix plan을 누르면 FL에 로드된 이펙트를 찾습니다. 악기명은 채널 또는 연결된 믹서 이름과 일치해야 하며 번호 지정도 가능합니다.

- 트랙 2 슬롯 0 선명하게
- 피아노 리버브 줄여줘
- 트랙 3 부드럽게 압축
- 트랙 4 remove_mud 강하게

기본 강도는 0.3, 강하게는 0.65입니다. 지원하는 명령은 mix.py의 intent 식별자와 workstation.py의 키워드를 사용합니다. 이펙트를 새로 로드하지 않습니다. 트랙, 슬롯, 이펙트, 조정 방향을 확인한 후 90초 이내에 Apply를 한 번 누르세요. 마스터나 중복 대상은 차단합니다. 변경을 시도한 뒤 파라미터를 다시 읽습니다. 확인 실패 시 실제 프로젝트를 먼저 점검하세요. 프로젝트 복사본에서 테스트하는 것을 권장합니다.

### 로컬 오디오와 레퍼런스

- Capture 5s는 누른 후 처리되는 플러그인 입력 5초를 분석해 보정한 스테레오 WAV를 저장합니다. FL에서 먼저 재생하세요. Stop으로 캡처를 취소할 수 있습니다. 독립 앱에서는 입력 장치와 음소거 상태를 확인하세요. 마이크 사용 시 피드백이 생기지 않도록 헤드폰을 사용하세요.
- Auto mix는 현재 세션의 마지막 편곡을 최대 60초까지 합성해 파트별 RMS를 조정하고 모노 WAV를 만듭니다. 피아노롤 미리듣기의 음소거는 적용하지 않습니다. 두 기능 모두 DC 제거와 위의 LUFS·피크 보정을 거쳐 24비트 PCM으로 내보냅니다. LUFS 또는 트루피크 기준 납품용 마스터링은 지원하지 않습니다.
- Ref WAV로 모노 또는 스테레오 WAV를 선택하세요. 첫 10초와 비교하고 레퍼런스의 통합 음량을 목표 설정에 사용합니다. 실제 결과는 입력과 피크 제한에 따라 달라집니다. Show WAV로 출력 위치를 엽니다.
- AI review를 선택하면 다음 캡처 또는 자동 믹스에서 선택한 모델에 입력, 레퍼런스, 출력의 피크, RMS, LUFS, 추정 dBTP와 대역 에너지 수치만 보냅니다. 모델 호출 비용이 발생할 수 있습니다. 리뷰 결과는 제안으로만 표시됩니다.
- 대화는 사용자 홈의 .flstudio-agent/sessions/세션ID/chat.txt에 평문 저장하고 창을 다시 열 때 마지막 12,000자를 표시합니다. 민감한 정보를 입력하지 마세요. 같은 프로젝트 세션 ID가 필요합니다. 출력은 .flstudio-agent/inbox에 남습니다. 원시 캡처는 정상 처리 후 삭제됩니다.

## v0.7 작곡과 믹싱

1. API keys로 키를 설정하고 OpenAI 또는 Anthropic의 도구 호출 지원 모델 ID를 입력하세요. Agent를 켠 뒤 원하는 편곡을 Compose로 요청합니다. 기본값은 꺼짐입니다.
2. Agent는 audition으로 편곡을 합성하고 음표 수, Peak, RMS, 주파수별 에너지를 확인합니다. 원래 설정에서 출발하는 후보를 하나 더 만들거나 select로 선택합니다. 모델 요청은 최대 3회이며 각각 비용이 발생할 수 있습니다. 모드가 켜지면 Smooth 대신 모델이 선택합니다. 원본 오디오를 모델로 전송하지 않습니다.
3. FL tempo를 함께 켜면 현재 BPM과 채널, 패턴, 라우팅 트랙 개수를 모델에 보내고 BPM을 고정합니다. 기존 요청 및 직전 편곡 설정도 모델로 전송됩니다. 세션의 버전 폴더에 agent.json으로 측정값과 선택 결과를 남깁니다.
4. Save taste를 켜고 작곡하면 장르, BPM, 키, 음계, 멜로디 변형이 사용자 홈의 .flstudio-agent/preferences.json에 저장됩니다. Use taste로 다음 요청에 불러옵니다. 두 옵션은 한 번만 적용되며 기기 내 세션들이 같은 파일을 사용합니다. 파일을 삭제하면 초기화됩니다.
5. INPUT은 미리듣기 합산 전의 플러그인 입력 신호입니다. 마지막 오디오 블록의 Peak와 RMS를 초당 10회 표시합니다. Mix 지표는 합성한 미리듣기의 측정값입니다.

### 믹서 도구

브리지 설정을 마치고 FL의 복사본 프로젝트를 재생한 상태에서 실행하세요. 설치된 런타임 폴더의 가상환경을 사용합니다. 다음은 트랙 2 예시입니다.

```sh
python mix.py 2
python mix.py 2 --intent remove_mud --intensity 0.3
python mix.py 2 --intent gentle_compression --slot 1
python mix.py 2 --intent more_space --slot 2
```

채널 목록과 지정한 트랙에 로드된 슬롯, 레벨을 조회합니다. Fruity Parametric EQ 2, Fruity Limiter 또는 FabFilter Pro-C, Fruity Reeverb 2를 대상으로 동작합니다. 호환 슬롯이 여러 개면 --slot으로 지정하세요. 새 악기는 로드하지 않습니다. 적용하려면 --apply를 붙이고 제안 내용을 검토한 뒤 APPLY를 입력하세요. 적용 직전 프로젝트와 슬롯, 파라미터를 비교하고 적용 후 실제 변경된 항목과 레벨을 다시 읽습니다. DAW 편집은 작곡용 모델 도구와 분리되어 있습니다.

## v0.6 피아노롤과 분석

- 생성한 전체 곡을 가로 시간축과 세로 음높이로 표시합니다. Piano, Bass, Melody, Drums를 켜고 끄면 미리듣기에서 해당 파트와 화면 밝기가 바뀝니다. 한 파트만 켜면 솔로로 들을 수 있습니다. MIDI 파일의 음표는 유지됩니다.
- Smooth를 켜고 작곡하면 멜로디 후보를 최대 네 개 렌더링해 연속 음정 이동과 완전5도를 초과한 도약이 가장 작은 후보를 선택합니다. 지정한 variation이 바뀔 수 있습니다. 복원 시에는 다시 탐색하지 않습니다.
- 표시하는 Peak와 RMS는 합성 미리듣기 전체 믹스 기준 dBFS입니다. Low, Mid, High는 250 Hz와 2 kHz로 나눈 FFT 에너지 비율입니다. 최대 60초까지만 분석합니다. 파트 음소거는 이 수치에 반영되지 않습니다.
- FL tempo 옵션은 프로젝트와 채널, 믹서, 패턴 목록, 라우팅을 조회해 해당 버전의 project.json에 로컬 저장합니다. Agent 모드에서는 위에 명시한 BPM과 개수 요약도 모델에 전달합니다. FL의 오디오 파일이나 전체 클립 내용은 수집하지 않습니다.

터미널에서 설치된 브리지와 기존 CLI 환경을 사용해 이펙트 파라미터를 확인할 수 있습니다. 플러그인 Mix plan은 별도 믹싱 명령을 지원합니다. 아래 첫 명령은 트랙 2, 슬롯 0의 실제 파라미터 번호를 조회합니다. 두 번째 명령은 예시 변경안을 출력합니다. 적용하려면 --apply를 추가하고 실제 파라미터와 값을 확인한 뒤 APPLY를 입력합니다. 마스터는 제외하며 브리지가 적용 여부를 검증하지 못하면 후속 호출을 중단합니다. 이미 반영된 값은 남을 수 있습니다.

```sh
python agent.py --fx 2 0
python agent.py --provider openai --model MODEL_ID "믹서 트랙 2, 이펙트 슬롯 0, 파라미터 번호 3을 정규화 값 0.4로 설정"
```

JUCE 기반 Studio Agent VST3는 믹서 효과입니다. 요청할 때마다 플러그인이 Python을 실행합니다. 기존 studio.py 상시 실행 프로세스는 종료하세요.

## 설치

1. Python 3.12와 Tk를 설치하세요. pip 의존성을 받기 위한 인터넷 연결이 필요합니다. FL Studio를 닫고 [VST3 빌드](https://github.com/shhong20/flstudio-agent/actions/workflows/vst.yml)에서 OS에 맞는 ZIP과 내부 tar.gz를 모두 풉니다.
2. Windows는 Install.cmd, macOS는 Install.command를 실행합니다. 터미널에서는 Windows의 경우 py -3.12 setup_studio.py, macOS는 python3 setup_studio.py로 설치할 수 있습니다. 코드 서명과 공증을 거친 배포판은 아닙니다. macOS는 CI 러너의 기본 아키텍처로 빌드됩니다.
3. 사용자 홈의 .flstudio-agent/runtime에 파이썬 환경이 설치됩니다. FL에서 Windows는 %LOCALAPPDATA%/Programs/Common/VST3, macOS는 ~/Library/Audio/Plug-Ins/VST3를 검색하세요. 이전 수동 설치본이 있으면 중복 검색에 주의하세요.
4. 선택 기능인 FL tempo는 Git과 FL 브리지가 필요합니다. 설치 시 setup_studio.py에 --setup-fl을 추가하고 하단 MIDI 포트 설정을 완료하세요. 사용 시 현재 프로젝트 템포를 반올림해 우선 적용합니다. 채널과 믹서의 이름이나 전체 목록은 전송하지 않습니다. Agent와 함께 사용하면 BPM과 채널·패턴·라우팅 트랙 개수는 모델로 보냅니다.

## 플러그인으로 작곡하기

믹서의 빈 효과 슬롯에 Studio Agent를 열고 offline을 선택합니다. 아래 요청을 한 줄씩 Compose로 보내세요.

```text
95 BPM F minor R&B 16마디 전체 편곡
5마디부터 8마디까지 베이스만 빼줘
7~8마디 베이스 추가
```

전체 편곡은 최소 4마디이며 인트로, 벌스, 후렴, 브릿지에 따라 악기와 진행이 바뀝니다. 구간 번호는 1부터 시작하며 양끝을 포함합니다. 오프라인 구간 수정은 파트 추가와 제외에 한정됩니다. 플러그인을 닫으면 화면의 대화는 사라집니다. FL 프로젝트에 저장된 세션 ID로 ~/.flstudio-agent/sessions 아래의 직전 설정을 이어갑니다. 복제한 인스턴스는 세션을 공유할 수 있습니다. 요청 처리 중에는 창을 열어 두세요.

- Preview로 최대 60초간 24 kHz 합성음을 믹서 입력에 더합니다. FL의 실제 악기 음색과 다릅니다. 볼륨을 낮추고 호스트가 해당 슬롯의 오디오를 처리하는 상태에서 사용하세요. Stop으로 종료하고 녹음과 렌더 전에 정지하세요.
- Show / Drag를 클릭하면 파일 위치를 열고, 드래그하면 전체 MIDI를 가져올 수 있습니다. FL의 가져오기 설정에서 트랙과 악기를 확인하세요. 열린 피아노롤 대상은 자동 전환하지 않습니다.
- v#에 1 등 이전 버전 번호를 입력하고 Restore를 누르면 해당 설정에서 새 버전을 생성합니다. FL 프로젝트의 편집 내용은 복원하지 않습니다. 버전과 MIDI는 사용자 홈 .flstudio-agent에 남습니다.
- OpenAI와 Anthropic은 API keys 창에서 키를 OS 자격 증명 저장소에 등록하고 모델 ID를 입력하세요. Ollama는 로컬 11434 포트와 모델 ID가 필요합니다. 모델에는 요청과 이전 편곡 설정을 보내며 Agent 모드에서는 후보별 측정값과 활성화한 프로젝트 요약도 포함합니다. 일부 응답은 진행란에 JSON 조각으로 표시됩니다. 형식이 잘못된 경우 한 번 더 요청해 비용이 추가될 수 있습니다. 시간 초과나 FL 변경은 재시도하지 않습니다.
- 요청은 로컬 파일을 사용하므로 신뢰할 수 있는 사용자 환경에서만 실행하세요. 창을 닫거나 응답 대기 시간이 지나도 이미 시작한 작업은 완료될 수 있습니다.

## 열린 피아노롤에 한 파트 추가

아래 브리지 설치를 완료한 후 복사한 프로젝트에서 원하는 악기의 빈 피아노롤을 열고 MCP Apply를 먼저 실행하세요. 터미널에서 생성한 MIDI 경로를 지정하세요.

```sh
python studio.py --apply-part bass --midi ".songs/dawn/0001/song.mid"
```

프로젝트, 채널, 믹서를 읽은 후 APPLY를 입력하면 채널 상태를 재확인하고 한 파트를 추가합니다. piano, bass, melody, drums 중 하나를 선택합니다. 4/4, 최대 64마디, 파트당 512노트까지 지원합니다. 대상 창 전환이나 동일한 채널 구성의 프로젝트 교체는 감지하지 못할 수 있습니다. 기존 노트와 겹칠 수 있고 템포는 변경하지 않습니다. 드럼은 GM 음높이입니다.

로컬 빌드는 CMake 3.22 이상, Git, C++17 컴파일러가 필요합니다. plugin/CMakeLists.txt의 JUCE 버전을 사용합니다.

```sh
cmake -S plugin -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release --target StudioAgent_VST3
```



## v0.3 멀티트랙 작곡

Python 3.12로 python install.py를 실행하고 .venv를 활성화하세요. 기존 설치도 mido 추가를 위해 갱신하세요. FL이나 API 키 없이 다음 두 명령을 차례로 실행할 수 있습니다.

```sh
python song.py dawn "감성적인 새벽 R&B 95BPM F minor 8마디"
python song.py dawn "베이스만 빼줘"
```

현재 폴더의 .songs/dawn/0001/song.mid와 0002/song.mid를 FL Studio에서 열어 비교하세요. 각 버전의 song.json에 편곡 설정을 저장합니다. 같은 세션은 마지막 설정에서 이어지며 원문 대화와 외부에서 수정한 MIDI는 불러오지 않습니다. 기존 버전은 유지됩니다.

- 기본값은 F minor, 86 BPM, 8마디입니다. 오프라인 입력은 R&B, EDM, 힙합, 발라드, BPM, 1~64마디, C major나 F# minor 같은 조성, 피아노·베이스·멜로디·드럼 추가와 제외를 인식합니다. 인식하지 못한 수식어는 무시할 수 있으니 출력 설정을 확인하세요. 장르를 바꾸면 별도 지정이 없는 한 장르 기본 템포가 적용됩니다.
- 모델 사용 시 요청과 직전 편곡 설정을 선택한 공급자에게 보내 변경할 필드를 받습니다. 리듬과 화성은 로컬 규칙으로 생성합니다. variation 0~3으로 멜로디 음 순서를 바꿉니다. Ollama는 로컬 11434 포트에 설치된 모델을 사용합니다. MODEL_ID는 실제 모델 이름으로 바꾸세요.
- --project 옵션은 FL 프로젝트의 BPM을 반올림해 우선 적용하고 채널명으로 악기 후보를 표시합니다. 프로젝트 정보는 로컬에서 처리합니다. 생성한 MIDI의 악기 배정과 가져오기는 수동입니다. 이 명령은 FL에 쓰지 않습니다.

```sh
python song.py dawn "멜로디를 다른 변형으로 바꿔줘" --provider openai --model MODEL_ID
python song.py dawn "발라드로 바꾸고 드럼은 빼줘" --provider anthropic --model MODEL_ID
python song.py dawn "베이스를 추가해줘" --provider ollama --model MODEL_ID
python song.py dawn "16마디" --project
```

한국어 요청을 GPT 또는 Claude로 해석하고 로컬 MCP 브리지로 FL Studio를 조작하는 Python CLI입니다. 피아노롤 입력, 프로젝트 조회, 믹서와 채널 제어, 드럼 편집, 템포와 재생 제어를 지원합니다. VST3 채팅 UI와 독립 앱은 상단 설치 안내를 참고하세요.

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

## v0.2 설치와 확인

Git과 Python 3.12가 필요합니다. 기본 설치는 python install.py로 진행합니다. 브리지까지 설치하려면 FL을 닫고 아래 첫 명령을 실행합니다. 외부 브리지 [고정 버전](https://github.com/rosasynthesiz/flstudio-mcp/tree/8abde8096c82a08607c18cb7e953bd1e07e1439d)이 FL 사용자 설정에 컨트롤러를 설치합니다. 설정 변경 없이 브리지 패키지만 설치하려면 --with-bridge를 사용하세요.

```sh
python install.py --setup-fl
python check_bridge.py
```

Windows는 loopMIDI에 FLStudioMCP RX와 FLStudioMCP TX 포트를 만들고 FL MIDI 설정에서 RX 입력을 Enable로 켜세요. Controller type은 FLStudioMCP로 설정하고 TX 출력과 포트 번호를 맞춥니다. macOS는 브리지 안내에 따라 가상 포트를 열고 FL을 실행하세요. 설치 후 위의 가상환경을 활성화하고 테스트 프로젝트에서 연결을 확인합니다.

```sh
python agent.py --status
python agent.py --compose chords --root 53
python agent.py --compose melody --root 53
python agent.py --drums 0 1 2
python agent.py --provider openai --model MODEL_ID "믹서 2번 팬을 -0.3으로 설정하고 채널 0번 음소거 해제"
python agent.py --history
python agent.py --undo
```

- --status는 연결 확인 후 프로젝트, 채널, 믹서 정보를 로컬에 표시합니다. 이 정보는 프롬프트에 자동으로 포함되지 않습니다. 채널 번호는 직접 지정하세요. 마스터 믹서 수정은 차단합니다.
- --compose는 MIDI 근음 36~60을 기준으로 자연단음계 4마디를 생성합니다. 두 파트를 각각 원하는 악기 피아노롤에 적용하세요.
- --drums는 킥, 스네어, 하이햇 순서입니다. 각 채널의 현재 패턴 첫 16스텝을 교체합니다. 빈 패턴에서 사용하세요.
- 쓰기 명령은 --apply와 APPLY 입력이 필요합니다. --undo는 브리지가 보관한 마지막 복구 가능 작업 한 건에만 적용됩니다. 다른 클라이언트의 변경일 수도 있으며 노트 복구는 보장하지 않습니다.
- ~/.flstudio-agent/history.jsonl에는 호출 시각, 도구명, 요청과 응답 여부만 남습니다. 복원용 백업이나 실제 FL 반영 증빙으로 사용할 수 없습니다.
