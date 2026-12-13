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
vm_source = vm_source.substring(0, start) + new_loop + vm_source.substring(end)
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
print("Reduced meter UI polling from 20 to 5 updates per second and stabilized its accessible name.")

