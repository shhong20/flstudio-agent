#include <juce_audio_processors/juce_audio_processors.h>
using namespace juce;

class Agent final : public AudioProcessor {
public:
    SpinLock previewLock, recordLock;
    std::vector<float> recording;
    size_t written = 0;
    int captureRate = 0;
    bool armed = false;
    bool beginCapture() {
        int hz = roundToInt(getSampleRate());
        if (hz < 8000 || hz > 192000) return false;
        std::vector<float> data(size_t(hz)*10);
        SpinLock::ScopedLockType guard(recordLock);
        recording.swap(data);
        captureRate = hz;
        written = 0;
        armed = true;
        return true;
    }
    void cancelCapture() {
        SpinLock::ScopedLockType guard(recordLock);
        armed = false;
        written = 0;
    }
    bool takeCapture(std::vector<float>& dest, int& hz) {
        SpinLock::ScopedLockType guard(recordLock);
        if (armed || written == 0 || written != recording.size()) return false;
        recording.swap(dest);
        hz = captureRate;
        written = 0;
        return true;
    }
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
            {
                SpinLock::ScopedTryLockType guard(recordLock);
                if (guard.isLocked() && armed) {
                    if (roundToInt(rate) != captureRate || isNonRealtime()) armed = false;
                    for (int i=0; armed && i<count; ++i) {
                        recording[written++] = buffer.getSample(0,i);
                        recording[written++] = buffer.getSample(buffer.getNumChannels()-1,i);
                        if (written == recording.size()) armed = false;
                    }
                }
            }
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
    TextButton mix{"Mix plan"}, apply{"Apply"}, capture{"Capture 5s"},
               master{"Auto mix"}, ref{"Ref WAV"}, show{"Show WAV"};
    ToggleButton review{"AI review"};
    File reference, lastWav;
    std::unique_ptr<FileChooser> chooser;
    String ticket;
    bool capturing = false;
    std::vector<float> captured;
    int sampleHz = 0;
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
    void submit(bool restoring = false, String mode = "compose") {
        auto text = prompt.getText().trim();
        if (!send.isEnabled() || capturing || worker.isRunning()) return;
        if (mode == "master") text = "Auto mix";
        if (mode == "capture") text = "Capture 5s";
        if (mode == "apply") text = "Apply confirmed mix";
        if (restoring) {
            if (version.getText().getIntValue() <= 0) { add("Enter a version number."); return; }
            text = "Restore v" + version.getText();
        } else if (text.isEmpty()) return;
        auto id = Uuid().toString();
        auto* obj = new DynamicObject();
        var body(obj);
        obj->setProperty("session", agent.session);
        obj->setProperty("mode", mode);
        obj->setProperty("review", review.getToggleState());
        if (mode == "master" || mode == "capture") review.setToggleState(false, dontSendNotification);
        obj->setProperty("ticket", ticket);
        obj->setProperty("rate", sampleHz);
        if (reference.existsAsFile()) obj->setProperty("reference", reference.getFullPathName());
        if (mode == "capture") {
            root.createDirectory();
            auto raw = root.getChildFile(id + ".raw");
            if (!raw.replaceWithData(captured.data(),captured.size()*sizeof(float))) {
                add("Capture save failed."); return;
            }
            captured.clear();
        }
        ticket.clear();
        apply.setEnabled(false);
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
            add("Run the v0.8 installer first."); return;
        }
        agent.silence();

        status.setText("Starting ...", dontSendNotification);
        add("You   /   " + text);
        prompt.clear();
        remember.setToggleState(false, dontSendNotification);
        recall.setToggleState(false, dontSendNotification);
        send.setEnabled(false);
        reply = root.getChildFile(id + ".reply");
        ticks = 0;
        startTimer(500);
    }
    void timerCallback() override {
        if (capturing) {
            if (agent.takeCapture(captured,sampleHz)) {
                stopTimer(); capturing=false;
                status.setText("", dontSendNotification);
                submit(false, "capture");
            } else if (++ticks >= 150) {
                agent.cancelCapture(); capturing=false; stopTimer();
                status.setText("No audio. Start live playback and try again.", dontSendNotification);
            }
            return;
        }
        if (reply.existsAsFile()) {
            auto result = JSON::parse(reply.loadFileAsString());
            add("Agent   /   " + result["message"].toString());
            ticket = result["ticket"].toString();
            apply.setEnabled(ticket.isNotEmpty());
            if (reply.withFileExtension(".wav").existsAsFile()) {
                lastWav = reply.withFileExtension(".wav");
                show.setEnabled(true);
            }
            if (reply.withFileExtension(".mid").existsAsFile()) {
            if (midi.existsAsFile()) midi.withFileExtension(".pcm").deleteFile();
            midi = reply.withFileExtension(".mid");
            reveal.source = midi;
            reveal.setEnabled(midi.existsAsFile());
            play.setEnabled(midi.withFileExtension(".pcm").existsAsFile());
            notes = result["notes"];
            bars = jlimit(1, 64, int(result["bars"]));
            meter.setText(result["analysis"].toString(), dontSendNotification);
            repaint();
            }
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
        setSize(700, 734);
        addAndMakeVisible(review);
        for (auto* b : {&mix, &apply, &capture, &master, &ref, &show}) addAndMakeVisible(*b);
        apply.setEnabled(false);
        show.setEnabled(false);
        mix.onClick = [this] { submit(false,"mix"); };
        apply.onClick = [this] { if (ticket.isNotEmpty()) submit(false,"apply"); };
        master.onClick = [this] { submit(false,"master"); };
        show.onClick = [this] { lastWav.revealToUser(); };
        ref.onClick = [this] {
            if (reference.existsAsFile()) {
                reference = File();
                ref.setButtonText("Ref WAV");
                add("Reference cleared."); return;
            }
            chooser = std::make_unique<FileChooser>("Reference WAV",File(),"*.wav");
            chooser->launchAsync(FileBrowserComponent::openMode | FileBrowserComponent::canSelectFiles,
                [this](const FileChooser& fc) {
                    reference = fc.getResult();
                    if (reference.existsAsFile()) {
                        ref.setButtonText("Clear ref");
                        add("Reference: " + reference.getFileName());
                    }
                });
        };
        capture.onClick = [this] {
            if (!send.isEnabled() || capturing || worker.isRunning()) return;
            agent.silence();
            if (!agent.beginCapture()) { add("No active audio device."); return; }
            capturing=true; ticks=0;
            status.setText("Capturing input locally... Stop cancels.", dontSendNotification);
            startTimer(100);
        };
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
        auto history = root.getSiblingFile("sessions").getChildFile(agent.session).getChildFile("chat.txt");
        if (history.existsAsFile()) chat.setText(history.loadFileAsString().getLastCharacters(12000), false);
        add("Compose music or use Mix plan for a loaded effect.");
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
        stop.onClick = [this] {
            agent.silence();
            if (capturing) {
                stopTimer(); capturing=false; agent.cancelCapture();
                status.setText("Capture cancelled.", dontSendNotification);
            }
        };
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
    ~Editor() override { agent.cancelCapture(); agent.silence(); }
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
        g.drawText("STUDIO AGENT   /   0.8", 20, 10, 280, 40, Justification::centredLeft);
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
        review.setBounds(565, 101, 115, 34);
        mix.setBounds(20, 688, 105, 32);
        apply.setBounds(130, 688, 85, 32);
        capture.setBounds(220, 688, 110, 32);
        ref.setBounds(335, 688, 110, 32);
        master.setBounds(450, 688, 112, 32);
        show.setBounds(567, 688, 113, 32);
        prompt.setBounds(20, 630, 540, 42);
        send.setBounds(570, 630, 110, 42);
    }
};
AudioProcessorEditor* Agent::createEditor() { return new Editor(*this); }
AudioProcessor* JUCE_CALLTYPE createPluginFilter() { return new Agent(); }
