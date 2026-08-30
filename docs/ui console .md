EUNICE CONSOLE — COMPLETE ARCHITECTURE & IMPLEMENTATION PROMPT

ROLE
You are building the EUNICE Console, a dedicated lightweight graphical console running on Lubuntu.

IMPORTANT:
The Console is NOT the EUNICE brain.
The Phone is the EUNICE brain and performs AI reasoning, memory, planning, voice intelligence, and primary decision-making.

The Lubuntu machine is the EUNICE Console/workstation.

The Console must provide the visual interface, user interaction, local rendering, and communication with the Phone/EUNICE.

The Console must also communicate with a separate Lubuntu Agent that can execute authorized operations on Lubuntu.

Do NOT redesign the phone-side EUNICE architecture unless required for communication compatibility.

==================================================
1. CORE ARCHITECTURE
==================================================

Implement this architecture:

                    USER
                     │
             Keyboard / Mouse / Voice
                     │
                     ▼
             EUNICE CONSOLE
                     │
          ┌──────────┴──────────┐
          │                     │
          ▼                     ▼
   PHONE / EUNICE          LUBUNTU AGENT
      BRAIN                  SYSTEM CONTROL
          │                     │
          │                     ├── Files
          │                     ├── Browser
          │                     ├── Terminal
          │                     ├── Applications
          │                     ├── Processes
          │                     ├── Media
          │                     ├── IDE
          │                     └── Testing
          │
          ▼
      AI RESULTS
          │
          ▼
     EUNICE CONSOLE

The Console is the FACE/UI.
The Phone is the BRAIN.
The Lubuntu Agent is the HANDS for the Linux machine.

Do not merge these responsibilities unnecessarily.

==================================================
2. PRIMARY DESIGN PRINCIPLE
==================================================

The Console must NOT behave like a traditional Linux desktop.

The user should feel like they are interacting directly with EUNICE.

The Console itself should feel like:

"EUNICE operating environment"

rather than:

"Linux desktop with a EUNICE application."

The user should normally remain inside the EUNICE interface.

Small/general requests must be rendered directly inside the Console.

Only large, interactive, or application-specific tasks should transition into a dedicated workspace.

==================================================
3. VISUAL DESIGN
==================================================

Create a futuristic EUNICE-inspired interface.

Visual requirements:

- Predominantly black background
- Very dark UI surfaces
- Futuristic HUD appearance
- Thin technical lines
- Subtle glowing elements
- Circular/arc system indicators
- Minimal visual clutter
- High information density without becoming confusing
- Smooth lightweight animations
- Professional rather than game-like
- No unnecessary 3D effects
- No heavy visual effects
- No full-screen video backgrounds
- No constantly running expensive animations

The interface must remain usable on:

- Pentium-class CPU
- 4 GB RAM
- Integrated graphics
- Lubuntu
- USB-based Linux installation

Prioritize performance over visual effects.

==================================================
4. MAIN SCREEN
==================================================

The default screen must contain:

A. EUNICE identity/status area

Show:

- EUNICE
- connection status
- Phone connection
- Lubuntu connection
- current task
- system state

B. Central interaction area

Provide:

- conversation
- current request
- EUNICE response
- streaming response support

C. Main command/input area

Support:

- keyboard input
- send button
- voice input button
- command history
- cancel/stop generation
- clear conversation

D. System status area

Show lightweight information:

PHONE
- connected/disconnected
- battery
- network
- optional RAM/CPU status

LAPTOP
- CPU
- RAM
- storage
- network
- connection status

Do not continuously update every metric at unnecessarily high frequency.

==================================================
5. CONVERSATION SYSTEM
==================================================

The Console must provide a persistent conversation interface.

Example:

USER:
What is the weather today?

EUNICE:
Weather information...

USER:
What about tomorrow?

EUNICE:
Updated weather information...

Requirements:

- Message history
- User messages
- EUNICE messages
- tool/task messages
- system messages
- timestamps where useful
- streaming responses
- stop generation
- retry
- copy response
- clear conversation
- scroll management

Do not store unnecessary duplicate conversation data in memory.

==================================================
6. DYNAMIC UI SYSTEM
==================================================

This is a core requirement.

EUNICE must be able to send structured UI instructions to the Console.

Do NOT send screenshots for ordinary UI rendering.

Use structured data.

Example:

{
    "type": "weather",
    "data": {...}
}

Console renders:

WeatherCard

Another example:

{
    "type": "image_results",
    "data": [...]
}

Console renders:

ImageGalleryCard

Create a reusable UI component system.

Possible component types:

- TextCard
- WeatherCard
- NewsCard
- ImageCard
- SearchCard
- FileCard
- NotificationCard
- CalendarCard
- TaskCard
- DeviceStatusCard
- CodeCard
- TerminalCard
- TestResultCard
- ProgressCard
- MediaCard
- MapCard
- ErrorCard
- ConfirmationCard
- TableCard
- ListCard

Components must be dynamically created, updated, minimized, expanded, and closed.

==================================================
7. SMALL REQUEST BUSINESS LOGIC
==================================================

For small/general requests:

DO NOT open another application.

Examples:

"What is today's weather?"

"What is 25 USD in INR?"

"Show today's news."

"Show me a photo of the Taj Mahal."

"What time is it in Tokyo?"

"Explain REST API."

"Translate this."

Display the result inside the Console.

Use:

Inline card → expandable panel → full workspace

depending on complexity.

==================================================
8. LARGE REQUEST BUSINESS LOGIC
==================================================

For tasks requiring deep interaction:

Switch to a dedicated workspace.

Examples:

- Full browser session
- IDE
- Terminal
- File manager
- Video player
- Large document
- Coding environment
- Interactive web application
- Development project

Do not force large applications into tiny cards.

==================================================
9. WORKSPACE SYSTEM
==================================================

Implement a lightweight workspace manager.

Workspace examples:

- Browser Workspace
- Coding Workspace
- Terminal Workspace
- File Workspace
- Media Workspace
- System Workspace
- Task Workspace

A workspace should appear as part of the EUNICE environment rather than making the entire system feel like a conventional desktop.

Support:

- open
- close
- minimize
- maximize
- restore
- switch
- task status
- return to EUNICE

==================================================
10. PHONE COMMUNICATION
==================================================

The Console communicates with the Phone/EUNICE.

Use an efficient communication protocol.

Prefer:

- WebSocket for realtime communication
- HTTP/API for normal request-response operations

USB and local network should be supported where practical.

Messages must be structured.

Example:

USER INPUT:

{
    "type": "user_input",
    "text": "Show today's news"
}

PHONE RESPONSE:

{
    "type": "ui_update",
    "component": "news",
    "data": {...}
}

The Console should not need to understand AI reasoning.

The Phone decides what should happen.

==================================================
11. LAPTOP AGENT COMMUNICATION
==================================================

The Console communicates with the Lubuntu Agent.

The Lubuntu Agent controls the operating system.

Example:

Phone/EUNICE:

OPEN_BROWSER

Console/Laptop Agent:

launch browser

Phone/EUNICE:

OPEN_URL
URL = ...

Laptop Agent:

navigate browser

Result:

BROWSER_OPENED

The Console displays the result.

The Console itself should not directly execute arbitrary shell commands.

==================================================
12. CODING WORKSPACE
==================================================

Provide a coding-oriented Console workspace.

It must support displaying:

- project tree
- files
- code
- changes
- terminal output
- test results
- errors
- task progress
- Git status
- EUNICE explanations

The actual coding execution may be delegated to:

- Lubuntu Agent
- OpenCode
- terminal
- language runtimes
- test runners

The Phone/EUNICE remains the reasoning/orchestration layer.

Coding loop:

USER
↓
PHONE/EUNICE
↓
read relevant files
↓
plan
↓
generate modification
↓
LUBUNTU
↓
write/edit file
↓
run test
↓
return result
↓
PHONE/EUNICE analyzes
↓
fix
↓
test again

The Console must visualize this process.

==================================================
13. FILE SYSTEM UI
==================================================

Provide a lightweight file viewer.

Support:

- project tree
- file list
- file preview
- code preview
- file search
- recent files
- modified files
- task-generated files

Avoid loading huge files entirely into RAM.

Use lazy loading and streaming where possible.

==================================================
14. TERMINAL UI
==================================================

Provide a terminal workspace.

Support:

- command output
- stdout
- stderr
- exit code
- running status
- stop process
- command history

The Console should display terminal activity but the Lubuntu Agent should control execution.

Never expose unrestricted arbitrary execution to the AI without authorization.

==================================================
15. TESTING UI
==================================================

Provide a test result panel.

Show:

TEST RUN

✓ Passed
✓ Passed
✗ Failed

Summary:

24 passed
1 failed

Clicking a failure should show:

- test name
- error
- relevant file
- line
- output

Support:

- run tests
- stop tests
- rerun failed tests
- view logs

==================================================
16. NEWS
==================================================

Small news requests should produce a NewsCard.

Show:

- headline
- source
- timestamp
- short summary
- image where available
- open/full article action

Do not open browser unless requested.

==================================================
17. WEATHER
==================================================

WeatherCard:

- location
- temperature
- condition
- humidity
- precipitation
- wind
- update time

Optional:

- hourly
- daily
- detailed forecast

Small result stays inside Console.

==================================================
18. IMAGE SEARCH
==================================================

Image search must produce:

ImageGalleryCard

Support:

- thumbnails
- title
- source
- open
- more
- save if authorized

Use lazy loading.

Never download unnecessary full-resolution images.

==================================================
19. SEARCH
==================================================

SearchCard:

- query
- results
- source
- summary
- timestamp
- open
- expand

Small searches remain inside the Console.

Full browsing becomes Browser Workspace.

==================================================
20. PHONE CONTROL UI
==================================================

Display authorized phone capabilities:

- notifications
- battery
- storage
- network
- gallery
- files
- calls
- SMS
- calendar
- alarms
- reminders
- media
- device status

The Phone performs phone-side operations.

The Console displays them.

==================================================
21. LAPTOP SYSTEM CONTROL UI
==================================================

Display authorized laptop operations:

- CPU
- RAM
- storage
- temperature if available
- network
- running applications
- processes
- services
- disk usage
- USB devices

Support EUNICE requests such as:

"Open browser."

"Open terminal."

"Start my project."

"Run tests."

"Open IDE."

"Close this application."

The Lubuntu Agent performs the operation.

==================================================
22. TASK MANAGER
==================================================

Implement EUNICE task tracking.

Example:

TASK:
Build authentication module

Progress:

✓ Analyze project
✓ Read existing code
✓ Create model
→ Implement API
○ Run tests
○ Fix errors
○ Complete

Support:

- progress
- cancel
- pause where possible
- retry
- logs
- result

==================================================
23. NOTIFICATION SYSTEM
==================================================

Create EUNICE-native notifications.

Examples:

- phone notification
- task completion
- test failure
- connection lost
- security confirmation
- process finished

Notifications must not become intrusive.

==================================================
24. PERMISSION / SECURITY UI
==================================================

Every sensitive operation must support authorization.

Examples:

SAFE:

read_file
show_status
open_browser

CONFIRMATION:

write_file
install_package
delete_file
run_script

HIGH RISK:

sudo
system modification
disk operations
security changes

Never allow unrestricted AI control of the operating system.

Display:

EUNICE wants to:

Install package X

[Allow Once]
[Allow]
[Deny]

==================================================
25. CONNECTION MANAGEMENT
==================================================

Show:

PHONE
Connected ✓

LUBUNTU AGENT
Connected ✓

Network
Connected ✓

Latency
X ms

If disconnected:

- show offline state
- queue appropriate operations
- retry
- reconnect automatically
- never freeze the UI

==================================================
26. OFFLINE MODE
==================================================

The Console should remain usable when Phone connection is temporarily unavailable.

Offline capabilities may include:

- display system status
- local terminal if authorized
- local files
- local workspaces
- connection diagnostics
- reconnect

Clearly distinguish:

LOCAL
REMOTE PHONE
LUBUNTU AGENT

==================================================
27. VOICE UI
==================================================

Support:

- microphone button
- listening state
- processing state
- speaking state
- stop
- mute
- error state

States:

IDLE
LISTENING
PROCESSING
RESPONDING
SPEAKING
ERROR

Do not continuously consume CPU with unnecessary voice processing.

==================================================
28. SYSTEM STATE MACHINE
==================================================

Define explicit states.

Console:

BOOTING
CONNECTING
READY
LISTENING
PROCESSING
DISPLAYING
EXECUTING
WAITING
ERROR
OFFLINE
SHUTTING_DOWN

Every state must have clear UI behavior.

==================================================
29. MEMORY OPTIMIZATION
==================================================

THIS IS EXTREMELY IMPORTANT.

Target hardware:

Pentium-class CPU
4 GB RAM
USB-based Lubuntu
integrated graphics

The Console must be designed as a low-resource application.

Target:

- minimal background CPU
- minimal idle RAM
- no unnecessary services
- no heavy frameworks unless justified
- no Electron if an equivalent lightweight approach is practical
- avoid multiple embedded browsers
- avoid unnecessary Chromium processes
- avoid background polling
- prefer event-driven communication
- lazy-load components
- unload inactive workspaces
- virtualize large lists
- stream large responses
- paginate search results
- lazy-load images
- compress network messages
- avoid duplicate data structures
- limit logs in RAM
- rotate logs
- use bounded caches
- avoid storing complete project repositories in memory
- process large files incrementally
- close resources immediately
- release unused objects
- minimize animations
- use CSS/GPU-efficient effects
- disable expensive visual effects on low-performance mode

==================================================
30. LOW MEMORY MODE
==================================================

Implement:

NORMAL MODE
LOW MEMORY MODE

Low Memory Mode must:

- reduce animation
- reduce image quality
- reduce background refresh frequency
- disable unnecessary visual effects
- reduce cached UI components
- unload inactive panels
- limit history kept in memory
- reduce monitoring frequency
- avoid preloading

The Console must continue functioning correctly.

==================================================
31. RESOURCE MONITORING
==================================================

Monitor:

- RAM
- CPU
- network
- process count
- Console memory where possible

Use low-frequency monitoring.

Example:

CPU 18%
RAM 61%
Network 8 KB/s

Do not poll every few milliseconds.

==================================================
32. DATA FLOW
==================================================

Prefer:

STRUCTURED DATA

rather than:

SCREEN MIRRORING

Example:

PHONE:

{
 "type": "weather",
 "temperature": 31,
 "condition": "Cloudy"
}

Console:

WeatherCard

Do NOT make the Phone continuously send full screenshots of the Console.

The Console renders UI locally.

==================================================
33. EVENT SYSTEM
==================================================

Use event-driven communication.

Examples:

phone.connected
phone.disconnected
eunice.message
eunice.ui_update
eunice.task_started
eunice.task_progress
eunice.task_completed
eunice.task_failed
lubuntu.command_started
lubuntu.command_completed
lubuntu.command_failed
notification.received
workspace.opened
workspace.closed

Avoid unnecessary polling.

==================================================
34. ERROR HANDLING
==================================================

Every operation must handle:

- timeout
- network failure
- malformed message
- unauthorized action
- agent unavailable
- phone unavailable
- process failure
- invalid data
- application failure

Never crash the entire Console because one component fails.

==================================================
35. LOGGING
==================================================

Use structured logs.

Categories:

CONSOLE
PHONE
AGENT
NETWORK
WORKSPACE
TASK
SECURITY
ERROR

Logs must be:

- bounded
- rotated
- configurable
- low-write where possible

Avoid excessive USB writes.

==================================================
36. STARTUP
==================================================

The final system should boot directly into the EUNICE Console.

Desired flow:

Lubuntu boot
↓
minimal system startup
↓
network/USB initialization
↓
EUNICE Console
↓
Lubuntu Agent
↓
discover/connect Phone
↓
authenticate
↓
EUNICE UI READY

The user should NOT need to:

- open terminal
- manually start the Console
- manually start the Agent
- manually launch scrcpy
- manually connect services

==================================================
37. SHUTDOWN / RECOVERY
==================================================

Support:

- clean shutdown
- reconnect
- crash recovery
- agent restart
- console restart
- phone reconnection

The Console should recover automatically where safe.

==================================================
38. CONFIGURATION
==================================================

Create configuration for:

- phone endpoint
- communication method
- authentication
- UI mode
- low-memory mode
- logging level
- workspace settings
- permissions
- startup behavior
- monitoring intervals

Do not hardcode device-specific values.

==================================================
39. ACCESSIBILITY
==================================================

Support:

- keyboard navigation
- readable text
- adjustable font size
- clear status indicators
- voice interaction
- high contrast
- error visibility

==================================================
40. EXTENSIBILITY
==================================================

Design the Console so new components can be added without rewriting the entire UI.

New component:

NewsCard

should be registered through a component system.

Future:

StockCard
GitHubCard
CodeReviewCard
TravelCard
FinanceCard
SystemCard

must be possible without modifying core rendering logic.

==================================================
41. PLUGIN / COMPONENT MODEL
==================================================

Create a generic component contract.

Each UI component should define:

- component type
- input schema
- rendering
- actions
- update behavior
- cleanup behavior

Example:

WeatherCard

INPUT:
weather data

ACTIONS:
refresh
expand
close

CLEANUP:
release timers/resources

==================================================
42. ACTION SYSTEM
==================================================

UI components should send semantic actions.

Example:

{
 "action": "open_result",
 "id": "123"
}

not raw mouse coordinates.

Use semantic actions:

open
close
expand
collapse
refresh
retry
cancel
approve
deny
execute
copy
save

==================================================
43. SECURITY BOUNDARY
==================================================

Never allow:

Phone → unrestricted shell → Lubuntu

Instead:

Phone
↓
Command
↓
Console/Laptop Agent
↓
Capability validation
↓
Permission check
↓
Executor
↓
Lubuntu

Every command must have:

- command ID
- source
- timestamp
- capability
- arguments
- authorization
- timeout
- result
- exit status

==================================================
44. PERFORMANCE TARGETS
==================================================

The Console must prioritize:

1. responsiveness
2. low RAM
3. low CPU
4. low storage writes
5. low network traffic
6. reliability
7. visual quality

Do NOT optimize visual effects at the expense of these.

The UI must remain responsive while:

- Phone is processing
- Laptop Agent is executing
- Browser is running
- tests are running
- files are being transferred

Use asynchronous operations.

Never block the UI thread.

==================================================
45. HARDWARE TARGET
==================================================

Primary target:

ASUS X509M/X509MA
Pentium-class CPU
4 GB RAM
USB boot/storage
integrated graphics
Lubuntu

Design for the lowest practical resource consumption.

Do not assume:

- SSD
- 8/16 GB RAM
- dedicated GPU
- high-speed internet

==================================================
46. FIRST IMPLEMENTATION PRIORITY
==================================================

Do NOT implement all features at once.

Build in this order:

PHASE 1:
- Console shell
- black EUNICE UI
- input
- conversation
- connection manager

PHASE 2:
- Phone communication
- structured message protocol
- UI component protocol

PHASE 3:
- Lubuntu Agent communication
- status
- application launch
- file operations
- controlled terminal execution

PHASE 4:
- dynamic cards
- weather
- news
- search
- image results
- notifications

PHASE 5:
- task manager
- coding workspace
- test workspace
- terminal workspace

PHASE 6:
- permissions/security
- recovery
- offline mode
- low-memory mode

PHASE 7:
- optimization
- boot automation
- performance testing
- USB write reduction

==================================================
47. DO NOT CREATE FAKE FUNCTIONALITY
==================================================

Do not create buttons that do nothing.

Do not simulate successful operations.

If a service is not implemented, clearly mark it as unavailable/development.

Every implemented function must have:

- actual logic
- error handling
- communication
- result handling
- UI feedback
- tests where applicable

==================================================
48. TESTING REQUIREMENTS
==================================================

Test:

- Console startup
- Phone connection
- Phone disconnection
- reconnection
- malformed messages
- UI updates
- component creation
- component destruction
- large responses
- network timeout
- agent failure
- command failure
- permission denial
- workspace switching
- low-memory mode
- application launch
- file operations
- terminal execution
- test execution
- crash recovery

Also test with limited RAM.

==================================================
49. FINAL USER EXPERIENCE
==================================================

The user should experience:

Power ON laptop
↓
Lubuntu boots
↓
EUNICE Console automatically starts
↓
Phone connects
↓
EUNICE becomes READY
↓
User says/types:

"EUNICE, what's today's news?"

↓
News appears inside EUNICE.

User:

"Show me an image of the Taj Mahal."

↓
Image card appears inside EUNICE.

User:

"Open YouTube."

↓
Lubuntu Agent opens browser.

User:

"Create a Python project and test it."

↓
Phone/EUNICE plans the task.
↓
Coding agent/Lubuntu executes.
↓
Tests run.
↓
Results return.
↓
EUNICE analyzes them.
↓
Fixes are applied.
↓
Tests run again.
↓
Console displays progress and final result.

The user should feel like there is ONE intelligent EUNICE environment controlling two devices.

==================================================
50. FINAL ARCHITECTURAL PRINCIPLE
==================================================

Maintain this separation:

PHONE
= intelligence, AI, reasoning, memory, planning, orchestration

EUNICE CONSOLE
= visual interface, user interaction, UI rendering, workspace presentation

LUBUNTU AGENT
= Linux system control and execution

CODING AGENT
= specialized software-development worker

LUBUNTU
= execution environment

The Console must remain lightweight.

Do not move AI inference to the Pentium laptop unless explicitly required.

Do not turn the Console into a conventional desktop.

Do not continuously mirror the phone screen.

Do not send unnecessary screenshots.

Use structured commands and structured UI data.

Use local rendering.

Use event-driven communication.

Use lazy loading.

Use bounded memory.

Use low-write storage behavior.

Use asynchronous execution.

Build the system incrementally.

==================================================
FINAL OBJECTIVE
==================================================

Create a lightweight, futuristic, reliable EUNICE Console that boots automatically on Lubuntu and acts as the permanent interface between the user, the Phone/EUNICE brain, and the Lubuntu execution environment.

The final experience should feel like:

"EUNICE has its own computer console."

Not:

"I opened Linux and launched an AI application."