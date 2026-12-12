    Scope scope;
    ComboBox lane;
    TextButton prev{"<"}, next{">"}, up{"+12"}, down{"-12"}, commit{"Save edit"},
               openSong{"Open"}, exportSong{"File"}, reset{"Revert"};
    File sourceFile;
    int base=0, offset=0, bottom=48, selected=-1, originPitch=0;
    double originTime=0;
    bool dirty=false, stretch=false;
    var original;
    const Colour tones[4]={Colour(0xff63ddc1),Colour(0xffffb875),Colour(0xffb09bff),Colour(0xff61b5fc)};
    void markDirty() {
        dirty=true;
        agent.silence();
        play.setEnabled(false);
        reveal.setEnabled(false);
        status.setText("Unsaved notes  /  Save edit to render, or Revert",dontSendNotification);
        repaint();
    }
    void initRoll() {
        addAndMakeVisible(scope);
        for(auto* b : {&prev,&next,&up,&down,&commit,&openSong,&exportSong,&reset})
            addAndMakeVisible(*b);
        addAndMakeVisible(lane);
        lane.addItemList({"Piano","Bass","Melody","Drums"},1);
        lane.setSelectedId(1,dontSendNotification);
        lane.onChange=[this] {
            int lows[]={48,30,60,30};
            bottom=lows[jlimit(0,3,lane.getSelectedId()-1)];
            repaint();
        };
        prev.onClick=[this]{offset=jmax(0,offset-4); repaint();};
        next.onClick=[this]{if(offset+4<bars) offset+=4; repaint();};
        up.onClick=[this]{bottom=jmin(104,bottom+12);repaint();};
        down.onClick=[this]{bottom=jmax(0,bottom-12);repaint();};
        commit.onClick=[this]{if(dirty) submit(false,"edit");};
        commit.setColour(TextButton::buttonColourId,Colour(0xff0c776c));
        reset.onClick=[this]{
            if(!dirty || !send.isEnabled()) return;
            draft().deleteFile(); recover.setEnabled(false);
            notes=original.clone(); dirty=false; play.setEnabled(true); reveal.setEnabled(true);
            status.setText("",dontSendNotification); repaint();
        };
        exportSong.onClick=[this]{
            if (dirty) { add("Save edits before exporting."); return; }
            auto doc=midi.withFileExtension(".studio");
            if(doc.existsAsFile()) doc.revealToUser(); else add("Compose or open a score first.");
        };
        openSong.onClick=[this]{
            if(dirty || !send.isEnabled()) return;
            chooser=std::make_unique<FileChooser>("Open Studio Agent score",File(),"*.studio");
            chooser->launchAsync(FileBrowserComponent::openMode | FileBrowserComponent::canSelectFiles,
                [this](const FileChooser& fc){
                    sourceFile=fc.getResult();
                    if(sourceFile.existsAsFile()) submit(false,"load");
                });
        };
    }
    void layoutRoll() {
        lane.setBounds(20,140,110,27);
        prev.setBounds(137,140,32,27); next.setBounds(172,140,32,27);
        down.setBounds(212,140,47,27); up.setBounds(263,140,47,27);
        commit.setBounds(320,140,94,27); reset.setBounds(418,140,73,27);
        openSong.setBounds(499,140,78,27); exportSong.setBounds(582,140,68,27);
        scope.setBounds(700,173,210,178);
    }
    Rectangle<float> tile(const Array<var>& n) const {
        return {60.f+640.f*(float(n[1])-offset)/4.f,192.f+(bottom+23-int(n[3]))*7.f,
                jmax(2.f,float(n[2])*160.f-1.f),6.f};
    }
    void paintRoll(Graphics& g) {
        g.setColour(Colour(0xffacbcd3)); g.setFont(12.f);
        g.drawText(ui("1/16   •   drag to move   •   Shift to resize","1/16   •   드래그 이동   •   Shift 길이 조정"),660,139,252,27,Justification::centredRight);
        for(int i=0;i<24;++i) {
            int pitch=bottom+23-i;
            int pc=pitch%12;
            bool black=pc==1 || pc==3 || pc==6 || pc==8 || pc==10;
            g.setColour(Colour(black ? 0xff151e30 : 0xff202b40));
            g.fillRect(20,192+7*i,680,7);
            if(pc==0 || pc==5) {
                g.setColour(Colour(0xffadbdd4));
                g.drawText(String(pitch),22,188+i*7,36,14,Justification::centred);
            }
        }
        for(int i=0;i<64;++i) {
            g.setColour(Colour(i%16==0 ? 0xff64708b : i%4==0 ? 0xff434e66 : 0xff2a3448));
            g.drawVerticalLine(60+i*10,192.f,360.f);
            if(i%16==0 && offset+i/16<bars) {
                g.setColour(Colour(0xffc9d7ec));
                g.drawText("BAR "+String(offset+i/16+1),64+i*10,172,110,18,Justification::left);
            }
        }
        auto* rows=notes.getArray();
        if(rows==nullptr) return;
        int active=lane.getSelectedId()-1;
        {
            Graphics::ScopedSaveState guard(g);
            g.reduceClipRegion(60,192,640,168);
            for(int pass=0;pass<2;++pass) for(const auto& row:*rows) {
                auto* n=row.getArray();
                if(!n || n->size()!=5) continue;
                int p=int((*n)[0]);
                if(p<0 || p>=4 || (p==active)!=(pass==1)) continue;
                g.setColour(tones[p].withAlpha(!tracks[p].getToggleState()?.09f:p==active?.96f:.25f));
                g.fillRoundedRectangle(tile(*n),1.6f);
            }
        }
        g.setFont(11.f);
        for(int p=0;p<4;++p) {
            int y=369+p*12;
            g.setColour(tones[p]);
            g.drawText(tracks[p].getButtonText(),20,y,55,12,Justification::left);
            g.setColour(Colour(0xff253249));g.fillRect(80,y+1,820,9);
        }
        for(const auto& row:*rows) {
            auto* n=row.getArray(); if(!n || n->size()!=5) continue;
            int p=int((*n)[0]); if(p<0||p>=4) continue;
            g.setColour(tones[p].withAlpha(tracks[p].getToggleState()?.8f:.14f));
            g.fillRect(80.f+820.f*float((*n)[1])/bars,371.f+12*p,jmax(1.f,820.f*float((*n)[2])/bars),7.f);
        }
        g.setColour(Colour(0xfff3f5fa));
        g.drawRect(80+820*offset/bars,367,820*jmin(4,bars-offset)/bars,51,1);
    }
    void mouseDown(const MouseEvent& e) override {
        selected=-1;
        if(!base || !send.isEnabled() || capturing) return;
        auto* rows=notes.getArray(); if(!rows) return;
        int part=lane.getSelectedId()-1;
        if(e.x>=80 && e.x<900 && e.y>=369 && e.y<417) {
            offset=(((e.x-80)*bars/820)/4)*4;
            lane.setSelectedId(1+(e.y-369)/12,sendNotificationSync);
            repaint(); return;
        }
        if(e.x<60 || e.x>=700 || e.y<192 || e.y>=360) return;
        for(int i=rows->size();--i>=0;) {
            auto* n=rows->getReference(i).getArray();
            if(!n || int((*n)[0])!=part || !tile(*n).contains(e.position)) continue;
            if(e.mods.isPopupMenu()) { rows->remove(i); markDirty(); return; }
            selected=i; stretch=e.mods.isShiftDown();
            originTime=double((*n)[stretch ? 2 : 1]); originPitch=int((*n)[3]); return;
        }
        double start=offset+((e.x-60)/10)/16.;
        if(start>=bars || e.mods.isPopupMenu()) return;
        rows->add(var(Array<var>{part,start,0.0625,bottom+23-(e.y-192)/7,88}));
        markDirty();
    }
    void mouseDrag(const MouseEvent& e) override {
        if(selected<0 || !send.isEnabled()) return;
        auto* n=notes.getArray()->getReference(selected).getArray();
        double value=originTime+roundToInt(e.getDistanceFromDragStartX()/10.f)/16.;
        if(stretch) n->set(2,jlimit(.0625,double(bars)-double((*n)[1]),value));
        else {
            n->set(1,jlimit(0.,double(bars)-double((*n)[2]),value));
            n->set(3,jlimit(0,127,originPitch-roundToInt(e.getDistanceFromDragStartY()/7.f)));
        }
        markDirty();
    }
    void mouseUp(const MouseEvent&) override { selected=-1; saveDraft(); }
