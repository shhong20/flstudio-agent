#include <juce_audio_processors/juce_audio_processors.h>
using namespace juce;

class Agent final : public AudioProcessor {
public:
    SpinLock previewLock;
    MemoryBlock audio;
    std::atomic<int> parts{15};
    std::atomic<float> inputPeak{0}, inputRms{0};
    std::atomic<unsigned> inputFrame{0};
    double cursor = -1, rate = 44100;
    void listen(File file) {
        MemoryBlock bytes;
        if (!file.existsAsFile() || file.getSize() > 24000 * 16 * 65 ||
            !file.loadFileAsData(bytes)) return;
        const SpinLock::ScopedLockType hold(previewLock);
        audio.swapWith(bytes);
        cursor = 0;
    }
    void silence() {
        const SpinLock::ScopedLockType hold(previewLock);
        cursor = -1;
    }
    String session = Uuid().toString();
    Agent() : AudioProcessor(BusesProperties().withInput("In", AudioChannelSet::stereo(), true)
                                              .withOutput("Out", AudioChannelSet::stereo(), true)) {}
    const String getName() const override { return "Studio Agent"; }
    bool isBusesLayoutSupported(const BusesLayout& b) const override {
        return b.getMainInputChannelSet() == b.getMainOutputChannelSet()
            && (b.getMainOutputChannelSet() == AudioChannelSet::stereo()
                || b.getMainOutputChannelSet() == AudioChannelSet::mono());
    }
    void prepareToPlay(double hz, int) override { rate = hz; }
    void releaseResources() override {}
    void processBlock(AudioBuffer<float>& buffer, MidiBuffer&) override {
        const int count = buffer.getNumSamples();
        if (count > 0 && buffer.getNumChannels() > 0) {
            float power = 0.0f;
            for (int c = 0; c < buffer.getNumChannels(); ++c) {
                auto level = buffer.getRMSLevel(c, 0, count);
                power += level * level;
            }
            inputPeak.store(buffer.getMagnitude(0, count));
            inputRms.store(std::sqrt(power / buffer.getNumChannels()));
            ++inputFrame;
        }
        const SpinLock::ScopedTryLockType hold(previewLock);
        if (!hold.isLocked() || cursor < 0 || rate <= 0 || isNonRealtime()) return;
        auto* samples = static_cast<const float*>(audio.getData());
        const auto size = audio.getSize() / (4 * sizeof(float));
        const int mask = parts.load();
        for (int i = 0; i < buffer.getNumSamples(); ++i) {
            const auto k = static_cast<size_t>(cursor);
            if (k + 1 >= size) { cursor = -1; break; }
            float x = 0;
            for (int part = 0; part < 4; ++part) {
                if ((mask & (1 << part)) == 0) continue;
                auto at = k * 4 + part;
                x += samples[at] + (samples[at+4] - samples[at]) * float(cursor-k);
            }
            if (std::isfinite(x))
                for (int c = 0; c < buffer.getNumChannels(); ++c)
                    buffer.addSample(c, i, jlimit(-0.4f, 0.4f, x));
            cursor += 24000.0 / rate;
        }
    }
    double getTailLengthSeconds() const override { return 0; }
    bool acceptsMidi() const override { return false; }
    bool producesMidi() const override { return false; }
    bool isMidiEffect() const override { return false; }
    int getNumPrograms() override { return 1; }
    int getCurrentProgram() override { return 0; }
    void setCurrentProgram(int) override {}
    const String getProgramName(int) override { return {}; }
    void changeProgramName(int, const String&) override {}
    void getStateInformation(MemoryBlock& data) override {
        MemoryOutputStream stream(data, false);
        stream.writeString(session);
    }
    void setStateInformation(const void* data, int size) override {
        auto id = MemoryInputStream(data, (size_t)size, false).readString();
        if (id.length() == 32 && id.containsOnly("0123456789abcdef")) session = id;
    }
    bool hasEditor() const override { return true; }
    AudioProcessorEditor* createEditor() override;
};

class MidiButton final : public TextButton {
public:
    MidiButton() : TextButton("Show / Drag") {}
    File source;
    void mouseDrag(const MouseEvent& e) override {
        if (isEnabled() && e.getDistanceFromDragStart() > 6 && source.existsAsFile() && !dragging) {
            dragging = true;
            DragAndDropContainer::performExternalDragDropOfFiles(
                StringArray{source.getFullPathName()}, false, this);
        }
    }
    void mouseUp(const MouseEvent& e) override {
        if (!dragging) TextButton::mouseUp(e);
        else setState(buttonNormal);
        dragging = false;
    }
private:
    bool dragging = false;
};

class InputMeter final : public Label, private Timer {
    Agent& processor;
    unsigned frame = 0;
    void timerCallback() override {
        auto next = processor.inputFrame.load();
        String label = "INPUT    idle";
        if (next != frame) {
            frame = next;
            label = "INPUT    Peak " + Decibels::toString(Decibels::gainToDecibels(processor.inputPeak.load()), 1)
                  + "    RMS " + Decibels::toString(Decibels::gainToDecibels(processor.inputRms.load()), 1);
        }
        setText(label, dontSendNotification);
    }
public:
    explicit InputMeter(Agent& a) : processor(a) {
        setColour(Label::textColourId, Colour(0xff76edce));
        startTimerHz(10);
    }
};

class Editor final : public AudioProcessorEditor, private Timer {
    Agent& agent;
    TextEditor chat, prompt;
    TextButton send{"Compose"};
    MidiButton reveal;
    ComboBox provider;
    TextButton play{"Preview"}, stop{"Stop"}, settings{"API keys"}, restore{"Restore"};
    ToggleButton project{"FL tempo"};
    TextEditor model, version;
    Label status, meter;
    InputMeter input;
    ToggleButton loop{"Agent"}, remember{"Save taste"}, recall{"Use taste"};
    ToggleButton tracks[4], smooth{"Smooth"};
    var notes;
    int bars = 1;
    void updateMask() {
        int mask = 0;
        for (int i=0; i<4; ++i)
            if (tracks[i].getToggleState()) mask |= (1 << i);
        agent.parts.store(mask);
        repaint();
    }
    ChildProcess worker, prefs;
    bool launch(ChildProcess& proc, String action) {
        auto runtime = root.getSiblingFile("runtime");
       #if JUCE_WINDOWS
        auto python = runtime.getChildFile(".venv/Scripts/python.exe");
       #else
        auto python = runtime.getChildFile(".venv/bin/python");
       #endif
        if (!python.existsAsFile()) return false;
        return proc.start(StringArray{python.getFullPathName(), "-I",
            runtime.getChildFile("launch.py").getFullPathName(), action}, 0);
    }
    File root = File::getSpecialLocation(File::userHomeDirectory).getChildFile(".flstudio-agent/inbox");
    File reply, midi;
    int ticks = 0;
    void add(String line) {
        chat.moveCaretToEnd();
        chat.insertTextAtCaret(line + "\n\n");
    }
    void submit(bool restoring = false) {
        auto text = prompt.getText().trim();
        if (!send.isEnabled()) return;
        if (restoring) {
            if (version.getText().getIntValue() <= 0) { add("Enter a version number."); return; }
            text = "Restore v" + version.getText();
        } else if (text.isEmpty()) return;
        auto id = Uuid().toString();
        auto* obj = new DynamicObject();
        var body(obj);
        obj->setProperty("session", agent.session);
        obj->setProperty("prompt", text);
        obj->setProperty("provider", provider.getText());
        obj->setProperty("model", model.getText().trim());
        obj->setProperty("project", project.getToggleState() && !restoring);
        obj->setProperty("restore", restoring ? version.getText().getIntValue() : 0);
        obj->setProperty("smooth", smooth.getToggleState());
        obj->setProperty("agent", loop.getToggleState());
        obj->setProperty("remember", remember.getToggleState());
        obj->setProperty("recall", recall.getToggleState());
        auto temp = root.getChildFile(id + ".tmp");
        if (root.createDirectory().failed() || !temp.replaceWithText(JSON::toString(body))
            || !temp.moveFileTo(root.getChildFile(id + ".request"))) {
            add("Cannot write request."); return;
        }
        if (!launch(worker, id)) {
            root.getChildFile(id + ".request").deleteFile();
            add("Run the v0.7 installer first."); return;
        }
        agent.silence();
        if (midi.existsAsFile()) midi.withFileExtension(".pcm").deleteFile();
        play.setEnabled(false);
        status.setText("Starting ...", dontSendNotification);
        add("You   /   " + text);
        prompt.clear();
        remember.setToggleState(false, dontSendNotification);
        recall.setToggleState(false, dontSendNotification);
        send.setEnabled(false);
        reveal.setEnabled(false);
        reply = root.getChildFile(id + ".reply");
        ticks = 0;
        startTimer(500);
    }
    void timerCallback() override {
        if (reply.existsAsFile()) {
            auto result = JSON::parse(reply.loadFileAsString());
            add("Agent   /   " + result["message"].toString());
            midi = root.getChildFile(reply.getFileNameWithoutExtension() + ".mid");
            reveal.source = midi;
            reveal.setEnabled(midi.existsAsFile());
            play.setEnabled(midi.withFileExtension(".pcm").existsAsFile());
            notes = result["notes"];
            bars = jlimit(1, 64, int(result["bars"]));
            meter.setText(result["analysis"].toString(), dontSendNotification);
            repaint();
            reply.deleteFile();
        } else if (++ticks < 240) {
            auto progress = reply.withFileExtension(".progress");
            if (progress.existsAsFile())
                status.setText(progress.loadFileAsString().substring(0, 180), dontSendNotification);
            if (ticks > 6 && !worker.isRunning()) {
                add("Worker exited without reply. Check installation.");
                stopTimer(); send.setEnabled(true); status.setText("", dontSendNotification);
            }
            return;
        } else {
            root.getChildFile(reply.getFileNameWithoutExtension() + ".request").deleteFile();
            add("Timed out. Check worker before retrying.");
        }
        status.setText("", dontSendNotification);
        stopTimer();
        send.setEnabled(true);
    }
public:
    explicit Editor(Agent& a) : AudioProcessorEditor(a), agent(a), input(a) {
        setSize(700, 694);
        addAndMakeVisible(input);
        for (auto* option : {&loop, &remember, &recall}) addAndMakeVisible(*option);
        loop.onClick = [this] { smooth.setEnabled(!loop.getToggleState()); };
        StringArray names{"Piano", "Bass", "Melody", "Drums"};
        for (int i = 0; i < 4; ++i) {
            auto& track = tracks[i];
            track.setButtonText(names[i]);
            addAndMakeVisible(track);
            track.setToggleState((agent.parts.load() & (1<<i)) != 0, dontSendNotification);
            track.onClick = [this] { updateMask(); };
        }
        addAndMakeVisible(meter);
        addAndMakeVisible(smooth);
        for (auto* box : {&prompt, &chat}) {
            addAndMakeVisible(*box);
            box->setColour(TextEditor::backgroundColourId, Colour(0xff202635));
            box->setColour(TextEditor::textColourId, Colours::white);
            box->setIndents(12, 9);
        }
        chat.setMultiLine(true);
        chat.setReadOnly(true);
        add("Studio Agent   /   Try:  8 bars R&B 95 BPM F minor");
        prompt.setInputRestrictions(1000);
        prompt.setTextToShowWhenEmpty("Describe your arrangement...", Colours::lightgrey);
        prompt.onReturnKey = [this] { submit(); };
        addAndMakeVisible(provider);
        provider.addItemList({"offline", "openai", "anthropic", "ollama"}, 1);
        provider.setSelectedId(1);
        for (auto* b : {&play, &stop, &settings, &restore}) addAndMakeVisible(*b);
        addAndMakeVisible(status);
        addAndMakeVisible(model);
        addAndMakeVisible(version);
        addAndMakeVisible(project);
        version.setInputRestrictions(6, "0123456789");
        version.setTextToShowWhenEmpty("v#", Colours::grey);
        model.setTextToShowWhenEmpty("Model ID", Colours::grey);
        model.setInputRestrictions(120);
        play.setEnabled(false);
        play.onClick = [this] { agent.listen(midi.withFileExtension(".pcm")); };
        stop.onClick = [this] { agent.silence(); };
        restore.onClick = [this] { submit(true); };
        settings.onClick = [this] {
            if (!prefs.isRunning() && !launch(prefs, "settings")) add("Install runtime first.");
        };
        addAndMakeVisible(send);
        addAndMakeVisible(reveal);
        reveal.setEnabled(false);
        send.setColour(TextButton::buttonColourId, Colour(0xff006c60));
        send.onClick = [this] { submit(); };
        reveal.onClick = [this] { midi.revealToUser(); };
    }
    ~Editor() override { agent.silence(); }
    void paint(Graphics& g) override {
        g.fillAll(Colour(0xff111623));
        g.setColour(Colour(0xff76edce));
        g.setFont(20.0f);
        g.setColour(Colour(0xff1c2538));
        g.fillRect(20, 144, 660, 162);
        for (int k=0; k<bars; k+=4) {
            if ((k / 4) % 2 == 0) {
                g.setColour(Colour(0xff222e45));
                g.fillRect(20+660*k/bars, 144, 660*jmin(4,bars-k)/bars, 162);
            }
        }
        g.setColour(Colour(0xff42506a));
        for (int i = 0; i <= bars; ++i)
            g.drawVerticalLine(20 + 660*i/bars, 144.f, 306.f);
        g.setFont(11.0f);
        g.setColour(Colour(0xffb5c7e2));
        for (int bar=0; bar<bars; bar+=bars>24 ? 4 : 1)
            g.drawText(String(bar+1), 23+660*bar/bars, 145, 24, 13, Justification::left);
        g.setFont(20.f);
        const Colour colours[] = {Colour(0xff63ddc1), Colour(0xffffb875),
                                  Colour(0xffb09bff), Colour(0xff61b5fc)};
        if (auto* rows = notes.getArray()) {
            for (const auto& row : *rows) {
                auto* n = row.getArray();
                if (n == nullptr || n->size() != 4) continue;
                int part = int((*n)[0]);
                if (part < 0 || part > 3) continue;
                auto alpha = tracks[part].getToggleState() ? 1.f : 0.12f;
                g.setColour(colours[part].withAlpha(alpha));
                float x = 20.f + 660.f * float((*n)[1]) / bars;
                float y = 301.f - 2.f * (int((*n)[3]) - 30);
                g.fillRect(x, jlimit(145.f, 302.f, y),
                           jmax(1.f, 660.f * float((*n)[2]) / bars), 3.f);
            }
        }
        g.setColour(Colour(0xff192d36));
        g.fillRoundedRectangle(20.f, 340.f, 315.f, 32.f, 6.f);
        g.setColour(Colour(0xff76edce));
        g.drawText("STUDIO AGENT   /   0.7", 20, 10, 280, 40, Justification::centredLeft);
    }
    void resized() override {
        provider.setBounds(276, 15, 116, 30);
        settings.setBounds(402, 15, 90, 30);
        reveal.setBounds(500, 15, 100, 30);
        model.setBounds(20, 58, 190, 30);
        project.setBounds(215, 58, 100, 30);
        version.setBounds(320, 58, 50, 30);
        restore.setBounds(375, 58, 75, 30);
        play.setBounds(455, 58, 80, 30);
        stop.setBounds(540, 58, 60, 30);
        smooth.setBounds(603, 58, 92, 30);
        for (int i = 0; i < 4; ++i) tracks[i].setBounds(20+135*i, 101, 132, 34);
        meter.setBounds(20, 308, 660, 30);
        input.setBounds(20, 340, 318, 32);
        loop.setBounds(348, 340, 92, 32);
        remember.setBounds(444, 340, 120, 32);
        recall.setBounds(566, 340, 112, 32);
        chat.setBounds(20, 385, 660, 196);
        status.setBounds(20, 584, 660, 36);
        prompt.setBounds(20, 630, 540, 42);
        send.setBounds(570, 630, 110, 42);
    }
};
AudioProcessorEditor* Agent::createEditor() { return new Editor(*this); }
AudioProcessor* JUCE_CALLTYPE createPluginFilter() { return new Agent(); }
