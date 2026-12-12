cmake_minimum_required(VERSION 3.22)
project(StudioAgent VERSION 1.0.0 LANGUAGES C CXX)
include(FetchContent)
FetchContent_Declare(JUCE GIT_REPOSITORY https://github.com/juce-framework/JUCE.git GIT_TAG 51a8a6d7aeae7326956d747737ccf1575e61e209)
FetchContent_MakeAvailable(JUCE)
juce_add_plugin(StudioAgent
    COMPANY_NAME "Studio Agent"
    BUNDLE_ID "com.shhong20.studioagent"
    PLUGIN_MANUFACTURER_CODE Shhg
    PLUGIN_CODE FsAg
    FORMATS VST3 Standalone
    MICROPHONE_PERMISSION_ENABLED TRUE
    MICROPHONE_PERMISSION_TEXT "Use selected audio input for local metering and five-second capture."
    PRODUCT_NAME "Studio Agent"
    EDITOR_WANTS_KEYBOARD_FOCUS TRUE)
target_sources(StudioAgent PRIVATE Plugin.cpp)
target_compile_features(StudioAgent PRIVATE cxx_std_17)
target_compile_definitions(StudioAgent PUBLIC JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0 JUCE_VST3_CAN_REPLACE_VST2=0)
target_link_libraries(StudioAgent PRIVATE juce::juce_audio_utils juce::juce_dsp)
if(MSVC)
    target_compile_options(StudioAgent PRIVATE /utf-8)
endif()
