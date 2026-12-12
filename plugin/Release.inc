    TextButton language{"EN"}, recover{"Recover"};
    bool korean=true;
    File draft() const {
        return root.getSiblingFile("sessions").getChildFile(agent.session).getChildFile("autosave.studio");
    }
    String ui(const char* en, const char* ko) const {
        return String::fromUTF8(korean ? ko : en);
    }
    void translate() {
        auto name = [this](Button& b,const char* en,const char* ko){ b.setButtonText(ui(en,ko)); };
        name(language,"한국어","EN"); name(recover,"Recover","복구");
        name(send,"Compose","작곡"); name(play,"Preview","미리듣기"); name(stop,"Stop","정지");
        name(reveal,"Show / Drag","MIDI 위치"); name(restore,"Restore","복원"); name(settings,"API keys","API 키");
        name(project,"FL tempo","FL 템포"); name(loop,"Agent","에이전트"); name(smooth,"Smooth","선율 보정");
        name(review,"AI review","AI 분석"); name(remember,"Save taste","취향 저장"); name(recall,"Use taste","취향 적용");
        name(mix,"Mix plan","믹싱 제안"); name(apply,"Apply","적용"); name(capture,"Capture 5s","5초 녹음");
        name(master,"Auto mix","자동 믹스"); name(show,"Show WAV","WAV 위치");
        if(reference.existsAsFile()) name(ref,"Clear ref","참조 해제"); else name(ref,"Ref WAV","참조 WAV");
        name(commit,"Save edit","편집 저장"); name(reset,"Revert","취소"); name(openSong,"Open","열기"); name(exportSong,"File","파일");
        const char* en[]={"Piano","Bass","Melody","Drums"};
        const char* ko[]={"피아노","베이스","멜로디","드럼"};
        for(int i=0;i<4;++i) {
            name(tracks[i],en[i],ko[i]);
            lane.changeItemText(i+1,ui(en[i],ko[i]));
        }
        prompt.setTextToShowWhenEmpty(ui("Try: 8 bars R&B 95 BPM F minor","예시  95 BPM F minor R&B 8마디 전체 편곡"), Colours::lightgrey);
        model.setTextToShowWhenEmpty(ui("Model ID","모델 ID"),Colours::grey);
        repaint();
    }
    void saveDraft() {
        if(!dirty || !midi.existsAsFile()) return;
        auto doc=JSON::parse(midi.withFileExtension(".studio").loadFileAsString());
        if(auto* obj=doc.getDynamicObject()) {
            obj->setProperty("notes",notes);
            TemporaryFile temp(draft());
            if(temp.getFile().replaceWithText(JSON::toString(doc,true)) && temp.overwriteTargetFileWithTemporary()) {
                recover.setEnabled(true);
                status.setText(ui("Draft saved locally. Save edit to render.","임시 저장됨. 편집 저장을 누르면 재생할 수 있어요."),dontSendNotification);
                return;
            }
        }
        status.setText(ui("Autosave failed","자동 저장 실패"),dontSendNotification);
    }
    void setupRelease() {
        addAndMakeVisible(language); addAndMakeVisible(recover);
        auto locale=root.getSiblingFile("locale.txt");
        korean=locale.loadFileAsString().trim()!="en";
        translate();
        language.onClick=[this,locale]{
            korean=!korean; translate();
            locale.getParentDirectory().createDirectory();
            locale.replaceWithText(korean?"ko":"en");
        };
        recover.setEnabled(draft().existsAsFile());
        recover.onClick=[this] {
            if(dirty || !send.isEnabled()) return;
            sourceFile=draft();
            if(sourceFile.existsAsFile()) submit(false,"load");
        };
        if(recover.isEnabled()) add(ui("Local draft found. Choose Recover.","임시 저장본이 있어요. 복구를 눌러 불러오세요."));
    }
