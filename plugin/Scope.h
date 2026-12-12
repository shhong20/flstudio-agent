// The audio thread only publishes samples. FFT and drawing run on the UI thread.
class Scope final : public Component, private Timer {
    Agent& agent;
    dsp::FFT fft{10};
    std::array<float,2048> data{};
    std::array<float,1024> wave{};
    void timerCallback() override {
        {
            SpinLock::ScopedLockType lock(agent.scopeLock);
            for(int i=0;i<1024;++i) wave[i]=agent.ring[(agent.head+i)%1024];
        }
        for(int i=0;i<1024;++i)
            data[i]=wave[i]*(.5f-.5f*std::cos(MathConstants<float>::twoPi*i/1023.f));
        fft.performFrequencyOnlyForwardTransform(data.data(),true);
        repaint();
    }
public:
    explicit Scope(Agent& a) : agent(a) { startTimerHz(20); }
    void paint(Graphics& g) override {
        g.fillAll(Colour(0xff111b2a));
        g.setColour(Colour(0xff364057));
        g.drawHorizontalLine(44,0.f,float(getWidth()));
        Path line;
        for(int i=0;i<getWidth();++i) {
            auto y=44.f-34.f*jlimit(-1.f,1.f,wave[i*1024/getWidth()]);
            if(i==0) line.startNewSubPath(0,y); else line.lineTo(float(i),y);
        }
        g.setColour(Colour(0xff6be3c4));
        g.strokePath(line,PathStrokeType(1.2f));
        for(int i=0;i<40;++i) {
            int a=int(std::pow(512.,i/40.)), b=int(std::pow(512.,(i+1)/40.));
            float peak=0;
            for(int k=a;k<jmax(a+1,b);++k) peak=jmax(peak,data[k]);
            int h=jlimit(0,72,roundToInt(72.f+Decibels::gainToDecibels(peak/256.f)));
            g.setColour(Colour(0xff968afa));
            g.fillRect(5+i*5,170-h,4,h);
        }
        g.setFont(11.f);
        g.setColour(Colour(0xffbccade));
        g.drawText("INPUT  /  LEFT",7,2,190,14,Justification::left);
        g.drawText("FFT   1024    /    LOG",7,80,190,14,Justification::left);
    }
};
