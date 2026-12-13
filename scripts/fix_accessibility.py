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

# The input meter previously pushed a new Compose UI state every 50 ms even
# while idle. That is 20 updates per second and can churn TalkBack's node tree.
view_model = Path("ClearMic-Android/app/src/main/java/com/clearmic/app/ui/ClearMicViewModel.kt")
vm_source = view_model.read_text(encoding="utf-8")
if "delay(50L)" not in vm_source:
    raise SystemExit("Expected 50 ms meter polling interval was not found")
vm_source = vm_source.replace("delay(50L)", "delay(200L)", 1)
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

