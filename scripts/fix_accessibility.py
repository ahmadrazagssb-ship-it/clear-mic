from pathlib import Path

path = Path("ClearMic-Android/app/src/main/java/com/clearmic/app/ui/ClearMicApp.kt")
source = path.read_text(encoding="utf-8")

# Keep each custom accessibility label and its underlying Button/Slider action
# in one merged semantics node, instead of creating a separate wrapper node.
old_count = source.count(".semantics {")
if old_count < 10:
    raise SystemExit(f"Expected UI semantics modifiers, found only {old_count}")
source = source.replace(".semantics {", ".semantics(mergeDescendants = true) {")

# The app previously announced every status change twice: once through the
# persistent Compose live region and again through View.announceForAccessibility.
# Keep the Compose live region as the single announcement channel.
source = source.replace("import androidx.compose.runtime.LaunchedEffect\n", "")
source = source.replace("import androidx.compose.ui.platform.LocalView\n", "")
source = source.replace("    val rootView = LocalView.current\n\n", "")
announcement = """    LaunchedEffect(state.repeatAnnouncementTick) {
        if (state.repeatAnnouncementTick > 0L) {
            @Suppress("DEPRECATION")
            rootView.announceForAccessibility(state.statusAnnouncement)
        }
    }

"""
if announcement not in source:
    raise SystemExit("Expected duplicate accessibility announcement block was not found")
source = source.replace(announcement, "")

path.write_text(source, encoding="utf-8")
print(f"Updated {old_count} semantics modifiers; removed duplicate announcement path.")

# The old meter loop published a new UI state every 50 ms even while idle.
# That repeatedly invalidated the entire Compose screen and made TalkBack's
# accessibility tree expensive to traverse. Poll only while audio work is active.
view_model = Path("ClearMic-Android/app/src/main/java/com/clearmic/app/ui/ClearMicViewModel.kt")
vm_source = view_model.read_text(encoding="utf-8")
start_marker = "    private fun startMeterLoop() {"
end_marker = "    private fun stopMeterLoop() {"
start = vm_source.find(start_marker)
end = vm_source.find(end_marker, start)
if start < 0 or end < 0:
    raise SystemExit("Could not locate complete meter loop in ClearMicViewModel.kt")
new_loop = """    private fun startMeterLoop() {
        if (meterJob?.isActive == true) return
        meterJob = viewModelScope.launch {
            while (isActive) {
                val current = _uiState.value
                val voiceRecording = current.voicePhase == RecordingPhase.RECORDING
                val karaokeRecording = current.karaokePhase == RecordingPhase.RECORDING
                val karaokePlaying = current.isKaraokePlaying
                val monitoring = current.liveMonitoringEnabled

                // Do not publish Compose state while the app is idle. This keeps
                // TalkBack's accessibility tree stable during normal navigation.
                if (!voiceRecording && !karaokeRecording && !karaokePlaying && !monitoring) {
                    delay(500L)
                    continue
                }

                val inputActive = voiceRecording || karaokeRecording || monitoring
                val level = if (inputActive) {
                    ClearMicNativeBridge.nativeGetInputLevel().coerceIn(0f, 1f)
                } else {
                    current.inputMeterLevel
                }
                val voiceDuration = if (voiceRecording) {
                    ClearMicNativeBridge.nativeGetVoiceRecordedDurationMs()
                } else {
                    current.voiceElapsedMs
                }
                val karaokeDuration = if (karaokeRecording) {
                    ClearMicNativeBridge.nativeGetKaraokeRecordedDurationMs()
                } else {
                    current.karaokeElapsedMs
                }
                val karaokePosition = if (karaokePlaying) {
                    ClearMicNativeBridge.nativeGetKaraokePositionMs()
                } else {
                    current.karaokePositionMs
                }
                val stillPlaying = if (karaokePlaying) {
                    ClearMicNativeBridge.nativeIsKaraokePlaying()
                } else {
                    false
                }

                _uiState.update { old ->
                    if (old.inputMeterLevel == level &&
                        old.voiceElapsedMs == voiceDuration &&
                        old.karaokeElapsedMs == karaokeDuration &&
                        old.karaokePositionMs == karaokePosition &&
                        old.isKaraokePlaying == stillPlaying
                    ) old else old.copy(
                        inputMeterLevel = level,
                        voiceElapsedMs = voiceDuration,
                        karaokeElapsedMs = karaokeDuration,
                        karaokePositionMs = karaokePosition,
                        isKaraokePlaying = stillPlaying
                    )
                }
                delay(250L)
            }
        }
    }

"""
vm_source = vm_source[:start] + new_loop + vm_source[end:]
view_model.write_text(vm_source, encoding="utf-8")

# Keep the meter's accessible name stable; expose the changing level as its
# value/state rather than rewriting its name on every meter refresh.
meter_old = '''contentDescription = "Mic input level ${(state.inputMeterLevel * 100).roundToInt()} percent"'''
meter_new = '''contentDescription = "Microphone input level"
                                    stateDescription = "${(state.inputMeterLevel * 100).roundToInt()} percent"'''
if meter_old not in source:
    raise SystemExit("Expected dynamic microphone meter description was not found")
source = source.replace(meter_old, meter_new)
path.write_text(source, encoding="utf-8")
print("Disabled idle UI polling and stabilized the microphone meter accessible name.")

# Do not start the native audio engine merely because a wired headset is
# connected or microphone permission is granted. Start it only when the user
# actually starts recording, karaoke playback, or live monitoring.
vm_source = view_model.read_text(encoding="utf-8")
vm_source = vm_source.replace(
    "    private var meterJob: Job? = null\\n",
    "    private var meterJob: Job? = null\\n    private var audioEngineStarted = false\\n",
    1
)
vm_source = vm_source.replace("""            if (_uiState.value.hasRecordPermission) {
                syncEngineWithHeadset(headset)
            }
""", "", 1)
vm_source = vm_source.replace("""            syncEngineWithHeadset(_uiState.value.headsetState)
""", "", 1)
vm_source = vm_source.replace("""        if (_uiState.value.hasRecordPermission) {
            syncEngineWithHeadset(headset)
        }
""", "", 1)

sync_start = vm_source.find("    private fun syncEngineWithHeadset(headset: WiredHeadsetState) {")
apply_start = vm_source.find("    private fun applyAllDspParameters() {", sync_start)
if sync_start < 0 or apply_start < 0:
    raise SystemExit("Could not locate automatic headset engine startup function")
engine_helper = """    private fun ensureAudioEngine(): Boolean {
        if (audioEngineStarted) return true
        val state = _uiState.value
        if (!state.headsetState.isConnected || !state.hasRecordPermission) return false
        val started = ClearMicNativeBridge.nativeStartEngine(
            state.headsetState.inputDeviceId,
            state.headsetState.outputDeviceId
        )
        if (!started) return false
        audioEngineStarted = true
        applyAllDspParameters()
        val latency = ClearMicNativeBridge.nativeGetLiveLatencyMs()
        _uiState.update { it.copy(liveLatencyMs = latency) }
        startMeterLoop()
        return true
    }

"""
vm_source = vm_source[:sync_start] + engine_helper + vm_source[apply_start:]

old = """            val ok = ClearMicNativeBridge.nativeStartVoiceRecording(draft.absolutePath)
            if (ok) {
"""
new = """            if (!ensureAudioEngine()) {
                draft.delete()
                _uiState.update { it.copy(statusAnnouncement = "Could not start external microphone audio engine") }
                return@launch
            }
            val ok = ClearMicNativeBridge.nativeStartVoiceRecording(draft.absolutePath)
            if (ok) {
"""
if old not in vm_source: raise SystemExit("Voice recording start call not found")
vm_source = vm_source.replace(old, new, 1)

old = """        viewModelScope.launch(Dispatchers.IO) {
            if (!state.isKaraokePlaying) {
                ClearMicNativeBridge.nativePlayKaraoke()
            }
            val ok = ClearMicNativeBridge.nativeStartKaraokeRecording(draft.absolutePath)
"""
new = """        viewModelScope.launch(Dispatchers.IO) {
            if (!ensureAudioEngine()) {
                draft.delete()
                _uiState.update { it.copy(statusAnnouncement = "Could not start external microphone audio engine") }
                return@launch
            }
            if (!state.isKaraokePlaying) {
                ClearMicNativeBridge.nativePlayKaraoke()
            }
            val ok = ClearMicNativeBridge.nativeStartKaraokeRecording(draft.absolutePath)
"""
if old not in vm_source: raise SystemExit("Karaoke recording start block not found")
vm_source = vm_source.replace(old, new, 1)

old = """        repository.stopPlayback()
        ClearMicNativeBridge.nativePlayKaraoke()
        _uiState.update {
            it.copy(
                isKaraokePlaying = true,
                statusAnnouncement = "Playing karaoke ${state.karaokeFileName}"
            )
        }
"""
new = """        viewModelScope.launch(Dispatchers.IO) {
            if (!ensureAudioEngine()) {
                _uiState.update { it.copy(statusAnnouncement = "Could not start external audio engine") }
                return@launch
            }
            repository.stopPlayback()
            ClearMicNativeBridge.nativePlayKaraoke()
            _uiState.update {
                it.copy(
                    isKaraokePlaying = true,
                    statusAnnouncement = "Playing karaoke ${state.karaokeFileName}"
                )
            }
        }
"""
if old not in vm_source: raise SystemExit("Karaoke playback block not found")
vm_source = vm_source.replace(old, new, 1)

old = """    fun toggleLiveMonitoring() {
        val next = !_uiState.value.liveMonitoringEnabled
        ClearMicNativeBridge.nativeSetLiveMonitoring(next)
        _uiState.update {
            it.copy(liveMonitoringEnabled = next, statusAnnouncement = if (next) "Live Monitoring On" else "Live Monitoring Off")
        }
    }
"""
new = """    fun toggleLiveMonitoring() {
        val next = !_uiState.value.liveMonitoringEnabled
        viewModelScope.launch(Dispatchers.IO) {
            if (next && !ensureAudioEngine()) {
                _uiState.update { it.copy(statusAnnouncement = "Could not start external audio engine") }
                return@launch
            }
            ClearMicNativeBridge.nativeSetLiveMonitoring(next)
            _uiState.update {
                it.copy(liveMonitoringEnabled = next, statusAnnouncement = if (next) "Live Monitoring On" else "Live Monitoring Off")
            }
        }
    }
"""
if old not in vm_source: raise SystemExit("Monitoring toggle block not found")
vm_source = vm_source.replace(old, new, 1)

vm_source = vm_source.replace(
    "            ClearMicNativeBridge.nativeStopEngine()\\n            stopMeterLoop()",
    "            ClearMicNativeBridge.nativeStopEngine()\\n            audioEngineStarted = false\\n            stopMeterLoop()",
    1
)
vm_source = vm_source.replace(
    "        ClearMicNativeBridge.nativeStopEngine()\\n        headsetManager.stopListening()",
    "        ClearMicNativeBridge.nativeStopEngine()\\n        audioEngineStarted = false\\n        headsetManager.stopListening()",
    1
)
if "syncEngineWithHeadset(" in vm_source:
    raise SystemExit("An automatic syncEngineWithHeadset call remains")
view_model.write_text(vm_source, encoding="utf-8")
print("Changed audio engine startup to on-demand only; headset connection alone no longer opens the microphone engine.")


