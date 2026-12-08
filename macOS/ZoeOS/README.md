# ZoeOS native macOS Xcode shell

Open this file in Xcode:

`macOS/ZoeOS/ZoeOS.xcodeproj`

The macOS app is a native SwiftUI shell around the existing ZoeOS local runtime.
It starts its own `run_zoeos.py` on an OS-assigned loopback port, verifies the
ZoeOS health response, and loads the child process's private owner-session URL
inside a nonpersistent `WKWebView`. No separate gateway launch is needed for
this shell. Python and any configured model services still remain dependencies.

The launch token stays in memory, is never displayed in the native error dialog,
and is not written to a file. Child output is continuously drained without being
forwarded to Xcode logs. A redirect from the owner URL to `/` does not reload the
page on every SwiftUI update. Restart launches a new session; the app does not
silently attach to an unrelated process on port 8765. Quit stops its own child.

## First run

1. Install Python 3.10 or newer and make sure `python3` is available in Terminal.
2. Open `ZoeOS.xcodeproj` in Xcode.
3. Select the **ZoeOS** scheme and **My Mac**.
4. Press Run.

The shared Xcode scheme sets `ZOEOS_REPO_PATH` to the repository root automatically. If you move the Xcode project outside the ZoeOS repository, set `ZOEOS_REPO_PATH` in **Product → Scheme → Edit Scheme → Run → Arguments → Environment Variables**.

## Architecture

The Xcode app does not duplicate the Cognitive Core, skills, voice, animation, or ZoeForge logic. Those remain in the existing ZoeOS Python runtime so the native shell and browser shell use the same brain and execution truth.

The app sandbox is intentionally disabled in this development target because the shell needs to launch the local Python runtime. Sandboxing can be revisited when the backend is bundled as a signed helper/service.

## Optional owned animation queue (development)

The inline monitor defaults to read-only journal inspection. To enable owner
controls for the reviewed generation scheduler, set the Xcode scheme environment
variable `ZOEOS_OWNED_ANIMATION_QUEUE` to an existing absolute private
user-owned directory (permissions 0700). The host may initialise its queue
database there. The option is accepted only for the native loopback server
with its parent lease. Do not point it at another running scheduler's journal.

Select **Animation Monitor → Owned queue controls**. Priority changes for
waiting jobs and cancellation of registered attempts require confirmation.
A cancellation request is not confirmation of worker shutdown; the terminal
journal remains authoritative. The existing ComfyUI generation route is not
connected to this experimental scheduler. Actual generation dispatch must
use the same host-owned queue instance and its reviewed dispatch methods;
the control endpoint does not launch models.
