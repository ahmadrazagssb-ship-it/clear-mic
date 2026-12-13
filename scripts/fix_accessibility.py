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
