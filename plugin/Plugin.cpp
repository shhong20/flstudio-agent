#include <juce_audio_processors/juce_audio_processors.h>
using namespace juce;

class Agent final : public AudioProcessor {
public:
    String session = Uuid().toString();
    Agent() : AudioProcessor(BusesProperties().withInput("In", AudioChannelSet::stereo(), true)
                                              .withOutput("Out", AudioChannelSet::stereo(), true)) {}
    const String getName() const override { return "Studio Agent"; }
    bool isBusesLayoutSupported(const BusesLayout& b) const override {
        return b.getMainInputChannelSet() == b.getMainOutputChannelSet()
            && (b.getMainOutputChannelSet() == AudioChannelSet::stereo()
                || b.getMainOutputChannelSet() == AudioChannelSet::mono());
    }
    void prepareToPlay(double, int) override {}
    void releaseResources() override {}
    void processBlock(AudioBuffer<float>&, MidiBuffer&) override {}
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

class Editor final : public AudioProcessorEditor, private Timer {
    Agent& agent;
    TextEditor chat, prompt;
    TextButton send{"Compose"}, reveal{"Show MIDI"};
    ComboBox provider;
    File root = File::getSpecialLocation(File::userHomeDirectory).getChildFile(".flstudio-agent/inbox");
    File reply, midi;
    int ticks = 0;
    void add(String line) {
        chat.moveCaretToEnd();
        chat.insertTextAtCaret(line + "\n\n");
    }
    void submit() {
        auto text = prompt.getText().trim();
        if (text.isEmpty() || !send.isEnabled()) return;
        auto id = Uuid().toString();
        auto* obj = new DynamicObject();
        var body(obj);
        obj->setProperty("session", agent.session);
        obj->setProperty("prompt", text);
        obj->setProperty("provider", provider.getText());
        auto temp = root.getChildFile(id + ".tmp");
        if (root.createDirectory().failed() || !temp.replaceWithText(JSON::toString(body))
            || !temp.moveFileTo(root.getChildFile(id + ".request"))) {
            add("Cannot write request."); return;
        }
        add("You   /   " + text);
        prompt.clear();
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
            reveal.setEnabled(midi.existsAsFile());
            reply.deleteFile();
        } else if (++ticks < 240) {
            if (ticks == 8) add("Waiting for python studio.py ...");
            return;
        } else {
            root.getChildFile(reply.getFileNameWithoutExtension() + ".request").deleteFile();
            add("Timed out. Check worker before retrying.");
        }
        stopTimer();
        send.setEnabled(true);
    }
public:
    explicit Editor(Agent& a) : AudioProcessorEditor(a), agent(a) {
        setSize(580, 440);
        for (auto* box : {&prompt, &chat}) {
            addAndMakeVisible(*box);
            box->setColour(TextEditor::backgroundColourId, Colour(0xff202635));
            box->setColour(TextEditor::textColourId, Colours::white);
            box->setIndents(12, 9);
        }
        chat.setMultiLine(true);
        chat.setReadOnly(true);
        add("Studio Agent   /   Start python studio.py, then try:  8 bars R&B 95 BPM F minor");
        prompt.setInputRestrictions(1000);
        prompt.setTextToShowWhenEmpty("Describe your arrangement...", Colours::lightgrey);
        prompt.onReturnKey = [this] { submit(); };
        addAndMakeVisible(provider);
        provider.addItemList({"offline", "openai", "anthropic", "ollama"}, 1);
        provider.setSelectedId(1);
        addAndMakeVisible(send);
        addAndMakeVisible(reveal);
        reveal.setEnabled(false);
        send.setColour(TextButton::buttonColourId, Colour(0xff006c60));
        send.onClick = [this] { submit(); };
        reveal.onClick = [this] { midi.revealToUser(); };
    }
    void paint(Graphics& g) override {
        g.fillAll(Colour(0xff111623));
        g.setColour(Colour(0xff76edce));
        g.setFont(20.0f);
        g.drawText("STUDIO AGENT   /   0.4", 20, 10, 280, 40, Justification::centredLeft);
    }
    void resized() override {
        provider.setBounds(302, 15, 125, 30);
        reveal.setBounds(436, 15, 124, 30);
        chat.setBounds(20, 62, 540, 300);
        prompt.setBounds(20, 378, 420, 42);
        send.setBounds(450, 378, 110, 42);
    }
};
AudioProcessorEditor* Agent::createEditor() { return new Editor(*this); }
AudioProcessor* JUCE_CALLTYPE createPluginFilter() { return new Agent(); }
