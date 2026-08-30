
                 PERSONAL EUNICE — ANDROID
                  COMPLETE COMPONENT LIST
============================================================


1. CORE AI / REASONING
----------------------

[LLM]
- Gemma 3 1B / 4B class
- Qwen small models as alternatives
- Quantized model (4-bit / 8-bit)
- Local inference runtime
- Model abstraction layer

Purpose:
- Understand user requests
- Reason about tasks
- Select tools
- Maintain conversation
- Plan multi-step tasks
- Explain answers
- Friendly conversation


2. AI MODEL RUNTIME
-------------------

- llama.cpp / compatible Android inference runtime
- LiteRT / MediaPipe-based options where appropriate
- NNAPI / Android hardware acceleration where supported
- CPU inference
- GPU acceleration where supported
- NPU acceleration where supported
- Model loading/unloading
- Model quantization
- Context/KV-cache management
- RAM management

Purpose:
Run AI locally while minimizing RAM, battery and CPU usage.


3. SPEECH-TO-TEXT
-----------------

[STT]

Possible:
- Whisper-family small models
- Android/local speech recognition alternatives
- Other lightweight on-device STT

Capabilities:
- Voice command
- Conversation
- Dictation
- Message reply
- Email writing
- Search queries


4. TEXT-TO-SPEECH
-----------------

[TTS]

Possible:
- Android TTS
- Piper-class local TTS
- Other lightweight local TTS

Capabilities:
- EUNICE speaks
- Reads notifications
- Reads emails
- Reads documents
- Speaks research results
- Conversational response


5. WAKE WORD / ACTIVATION
-------------------------

Possible:
- Porcupine
- openWakeWord
- Android-supported mechanisms

Example:

"Hey EUNICE"

→ activate assistant

Important:
Keep this extremely lightweight because it may run continuously.


6. INTENT ROUTER
----------------

A lightweight layer between user input and the LLM.

Responsibilities:

- Identify simple commands
- Identify complex requests
- Route to correct tool
- Avoid unnecessary LLM usage

Example:

"Set alarm for 7"

→ SET_ALARM

"Open Spotify"

→ OPEN_APP

"Research latest battery technology"

→ RESEARCH_AGENT


7. TOOL REGISTRY
----------------

Central registry of everything EUNICE can do.

Example:

Tools
├── AlarmTool
├── ReminderTool
├── NotificationTool
├── CallTool
├── MessageTool
├── EmailTool
├── GalleryTool
├── FileTool
├── BrowserTool
├── SearchTool
├── MapsTool
├── MediaTool
├── AppTool
├── CalendarTool
├── ContactTool
├── CameraTool
└── DeviceTool


8. ANDROID INTEGRATION LAYER
----------------------------

Android APIs / components for:

- Notifications
- Calls
- SMS where permitted
- Contacts
- Calendar
- Alarm
- Media
- Apps
- Storage
- Location
- Camera
- Microphone
- Accessibility where legitimately required
- Intent system
- Background services
- Foreground services where appropriate
- WorkManager
- Broadcast/event mechanisms


9. NOTIFICATION ENGINE
----------------------

- NotificationListenerService
- Notification parser
- Sender identification
- App identification
- Notification classification
- Priority detection
- Urgency detection
- User-defined priority contacts
- Notification summarization
- Notification history
- Notification response capability where supported


10. ATTENTION / PRIORITY ENGINE
-------------------------------

Determines:

IGNORE
LOW
NORMAL
IMPORTANT
URGENT

Inputs:

- Sender
- App
- Message content
- User preferences
- Current situation
- Time
- Current activity
- Previous conversation

Example:

Instagram:
→ low

College announcement:
→ important

Configured emergency contact + urgent message:
→ potentially urgent


11. SITUATION / CONTEXT ENGINE
------------------------------

EUNICE should understand:

- Current time
- Location
- Calendar
- Current app
- Device state
- Silent/DND mode
- Headphones
- Battery
- Driving context where available
- Meeting context
- Sleeping hours
- User activity

Purpose:

Understand when to speak and when to stay silent.


12. PERMISSION ENGINE
---------------------

Central permission management.

Examples:

READ_NOTIFICATION
SEND_MESSAGE
MAKE_CALL
READ_CONTACT
READ_EMAIL
SEND_EMAIL
READ_FILES
DELETE_FILES
LOCATION
MICROPHONE
CAMERA

EUNICE should know what it is allowed to do.


13. RISK ENGINE
---------------

Classify actions:

LOW RISK
- Open app
- Play music
- Search web

MEDIUM RISK
- Send message
- Send email
- Make call

HIGH RISK
- Delete files
- Financial action
- Security changes
- Account changes

High-risk actions:

→ ALWAYS require confirmation/authentication.


14. CONFIRMATION ENGINE
-----------------------

Example:

User:
"Send John this message."

EUNICE:
"I'll send 'I'll reach at 6' to John. Send it?"

User:
"Yes."

→ Execute.


15. ACTION VERIFICATION
-----------------------

Every tool returns:

SUCCESS
FAILURE
PARTIAL
REQUIRES_CONFIRMATION

EUNICE must verify before saying:

"Done."


16. ACTION HISTORY / AUDIT
--------------------------

Store:

- What EUNICE did
- When
- Which tool
- What permission
- Result
- User confirmation

User can ask:

"What did you do?"

"Why did you send this?"

"Which file did you access?"


17. MEMORY SYSTEM
-----------------

Separate memory types:

SHORT-TERM
- Current conversation

EPISODIC
- Important events

PREFERENCE
- User preferences

TASK
- Pending tasks

SEMANTIC
- Useful long-term knowledge

TEMPORARY
- Information that expires


18. MEMORY POLICY ENGINE
------------------------

This is extremely important for your idea.

EUNICE decides:

SAVE
TEMPORARILY SAVE
DO NOT SAVE
DELETE

Example:

User:
"My favorite music is..."

→ possibly preference memory

User:
"What's the weather today?"

→ don't permanently remember

User:
"Remember this for my project..."

→ explicit permanent memory


19. MEMORY DATABASE
-------------------

Local database:

- SQLite
- Room

Stores structured information:

- Preferences
- Tasks
- Events
- Contacts/context
- Memory metadata
- Tool history


20. VECTOR DATABASE / VECTOR INDEX
----------------------------------

For semantic memory/search.

Possible:

- SQLite + vector extension
- LanceDB-type local approach
- FAISS-type local indexing
- Other Android-compatible vector indexes

Purpose:

"What was that document I read about..."

instead of exact keyword search.


21. EMBEDDING MODEL
-------------------

Small local embedding model.

Used for:

- Memory search
- Document search
- Photo search
- Semantic search
- Conversation retrieval


22. RAG ENGINE
-------------

Retrieval-Augmented Generation.

Pipeline:

User question
      ↓
Search local knowledge
      ↓
Retrieve relevant information
      ↓
Give context to LLM
      ↓
Generate answer

Used for:

- Documents
- Personal memory
- Notes
- Research
- Local knowledge


23. DOCUMENT ENGINE
-------------------

Supports:

- PDF
- DOC/DOCX
- TXT
- PPT/PPTX
- CSV
- Images containing text
- Downloaded files

Capabilities:

- Index
- Search
- OCR
- Extract text
- Summarize
- Question answering
- Open file


24. OCR ENGINE
--------------

For:

- Screenshots
- Scanned documents
- Photos
- Receipts
- Notes

Possible:

- ML Kit Text Recognition
- Local OCR alternatives



28. VIDEO ANALYSIS ENGINE
-------------------------

For videos:

- Metadata
- Thumbnail extraction
- Audio transcription
- Scene detection
- OCR
- Optional semantic embeddings
- Important-frame extraction

Don't process every video continuously.

Process/index on demand or during scheduled idle periods.


29. FILE MANAGEMENT ENGINE
--------------------------

Capabilities:

- Search
- Rename
- Move
- Copy
- Organize
- Open
- Delete
- Duplicate detection
- Content search

Destructive operations require confirmation.


30. EMAIL ENGINE
----------------

Integration with email provider APIs.

Capabilities:

- Search
- Read
- Summarize
- Categorize
- Draft
- Reply
- Send
- Important mail detection


31. COMMUNICATION ENGINE
-----------------------

Unified abstraction:

Messages
Calls
Email
Notifications

EUNICE can understand:

"John contacted me."

without necessarily caring whether it came through:

WhatsApp
SMS
Email
Call


32. CALL ENGINE
---------------

Capabilities where Android/device APIs permit:

- Caller identification
- Incoming call handling
- Call history
- Make call
- Missed call detection
- Call reminders
- Call-related context

Automatic call answering/rejecting/speaking requires careful Android
platform integration and permissions.


33. CHAT ENGINE
---------------

Capabilities:

- Read supported chat notifications
- Understand conversation
- Draft response
- Read response aloud
- Send response where supported
- Conversation context


34. BROWSER ENGINE
-----------------

Capabilities:

- Search web
- Open webpage
- Read page
- Extract content
- Summarize
- Compare sources
- Save page
- Bookmark
- Search previous research


35. WEB RESEARCH AGENT
---------------------

This is one of your main agents.

Capabilities:

- Search
- Open sources
- Extract information
- Compare information
- Identify contradictions
- Summarize
- Cite sources
- Produce research notes
- Save useful findings

This is where a stronger model may be activated.


36. MAP ENGINE
--------------

Capabilities:

- Destination
- Route
- ETA
- Stops
- Nearby places
- Route explanation
- Route changes
- Map search

Use available map APIs/intents instead of trying to control the map UI blindly.


37. MEDIA ENGINE
----------------

Supports:

- YouTube
- Spotify
- Local music
- Video
- Audio

Capabilities:

- Play
- Pause
- Resume
- Next
- Previous
- Search
- Volume
- Queue where supported


38. APP CONTROL ENGINE
----------------------

Capabilities:

- Open app
- Launch specific activity where supported
- Deep links
- App-specific APIs
- Intent handling

Don't rely on accessibility automation for everything.


39. REMINDER ENGINE
-------------------

- Reminder creation
- Reminder scheduling
- Recurring reminders
- Reminder completion
- Reminder expiration
- Reminder notification


40. CALENDAR ENGINE
-------------------

- Read calendar
- Create event
- Modify event
- Delete event
- Meeting reminders
- Schedule conflict detection


41. PERSONAL PLANNER
--------------------

Combines:

Calendar
+
Tasks
+
Reminders
+
Email
+
Notifications

Example:

"You have a meeting at 3 and your assignment is due at 5.
You should probably start now."

This is where EUNICE starts behaving like an assistant.


42. PROACTIVE ASSISTANT ENGINE
------------------------------

EUNICE shouldn't wait for commands.

It can detect:

- Important message
- Missed call
- Upcoming meeting
- Deadline
- Reminder
- Important email
- User-defined event

Then decide:

Should I interrupt?

Or:

Should I wait?


43. BEHAVIOR LEARNING ENGINE
----------------------------

Learn:

- Preferred reminder times
- Frequently used apps
- Important contacts
- Common workflows
- Communication style
- Common tasks
- User preferences

BUT:

Learning ≠ secretly changing behavior.

Important learned behaviors should be visible/controlable.


44. PERSONALIZATION ENGINE
--------------------------

Stores:

- Name
- Preferences
- Language
- Tone
- Common contacts
- Favorite apps
- Frequently used locations
- Work patterns
- Research interests

All user-controlled.


45. FRIENDLY PERSONALITY LAYER
------------------------------

Controls:

- Speaking style
- Friendly behavior
- Response length
- Humor boundaries
- Formality
- Emotional awareness

But personality must NEVER override:

- Safety
- Permissions
- User control
- Security policies


46. RESEARCH / KNOWLEDGE ENGINE
-------------------------------

Because you said you will use EUNICE heavily for research:

- Web search
- Source retrieval
- PDF research
- Local document retrieval
- RAG
- Citation tracking
- Research workspace
- Notes
- Knowledge graph later
- Topic memory
- Research history


47. KNOWLEDGE UPDATE SYSTEM
---------------------------

EUNICE can learn new information from:

- User
- Documents
- Web research
- Notes

But distinguish:

TEMPORARY KNOWLEDGE
from
PERSONAL MEMORY
from
GENERAL KNOWLEDGE.


48. KNOWLEDGE GRAPH (OPTIONAL V1.5)
-----------------------------------

Relationships such as:

John
 ↓
College
 ↓
Department
 ↓
Project

or:

Project X
 ↓
uses
 ↓
Technology Y

Useful later for deeper personal/research reasoning.


49. TASK / AGENT MANAGER
------------------------

Manages agents such as:

- Research Agent
- Planning Agent
- Document Agent
- Communication Agent
- Gallery Agent

Only activate the required agent.

Don't run every agent continuously.


50. AGENT MEMORY / CONTEXT
--------------------------

Each agent receives only:

- Relevant task
- Relevant memory
- Relevant files
- Relevant tools

Not the user's entire history.


51. EVENT BUS
-------------

Central event system.

Events:

NOTIFICATION_RECEIVED
CALL_RECEIVED
EMAIL_RECEIVED
LOCATION_CHANGED
REMINDER_DUE
CALENDAR_EVENT_APPROACHING
MEDIA_STARTED
BATTERY_LOW
USER_SPOKE

EUNICE reacts to events rather than continuously polling everything.


52. BACKGROUND PROCESSING
-------------------------

Use Android-compatible:

- WorkManager
- Foreground services where justified
- Broadcast/event mechanisms
- Scheduled jobs

Avoid permanent heavy background processes.


53. RESOURCE MANAGER
--------------------

Controls:

- RAM
- CPU
- GPU
- NPU
- Battery
- Model loading
- Model unloading

Example:

Idle:
→ no large LLM

Photo search:
→ load vision component

Research:
→ load stronger reasoning model

Finished:
→ unload


54. MODEL ORCHESTRATOR
----------------------

Decides:

Which model?

When?

For how long?

Example:

Simple command
→ no LLM

Normal conversation
→ 1B model

Complex reasoning
→ 4B model

Image understanding
→ vision model

Speech
→ STT

Speech output
→ TTS


55. LOCAL-FIRST ARCHITECTURE
----------------------------

Default:

Device
 ↓
Local processing
 ↓
Local model
 ↓
Local memory

Cloud only when necessary/allowed:

- Web research
- Cloud service API
- Optional stronger reasoning


56. NETWORK MANAGER
-------------------

Controls:

- Online/offline state
- Network permission
- Cloud fallback
- Web access
- API calls
- Retry
- Timeout
- Offline behavior


57. SECURITY LAYER
------------------

- Android Keystore
- Encrypted local storage
- Secure tokens
- OAuth
- Encryption
- Permission checks
- Authentication
- Secure memory
- Secure logs


58. SECRET / CREDENTIAL MANAGER
------------------------------

Never give the LLM raw:

- Passwords
- API keys
- OAuth tokens
- Authentication secrets

Tools should securely access credentials themselves.


59. SAFETY POLICY ENGINE
------------------------

Hard rules:

- No violence assistance
- No illegal activity
- No harmful actions
- No unauthorized access
- No privacy violations
- No manipulation
- No dangerous autonomous behavior

The assistant must remain within its defined boundaries.


60. USER-AUTHORITY POLICY
-------------------------

Default principle:

EUNICE assists.
USER decides.

Automatic decisions should be extremely limited.

Example:

Can automatically:
- Read low-risk notification
- Organize internal index
- Remind user
- Pause music

Ask before:
- Sending message
- Sending email
- Making important call

Always protect/confirm:
- Destructive actions
- Financial actions
- Security/account changes


61. CONFIRMATION MEMORY
-----------------------

User can define:

"Always ask before sending messages."

or:

"You can automatically pause music."

or:

"Never delete anything without asking."

These become policy rules.


62. OFFLINE MODE
----------------

When Internet is unavailable:

Still work:

- Local conversation
- Alarm
- Reminder
- Files
- Gallery
- Local memory
- Device control
- Local documents

Web research obviously requires connectivity.


63. UI
-----

One main EUNICE interface:

- Chat
- Voice
- Conversation history
- Current task
- Tool activity
- Memory
- Permissions
- Settings
- Research
- Files/images

But UI is NOT required for every interaction.


64. BACKGROUND / ZERO-UI INTERACTION
------------------------------------

Example:

Phone is locked.

John sends urgent message.

EUNICE:
→ detects
→ evaluates
→ speaks/alerts according to policy

User:
"Read it."

→ reads

User:
"Reply I'll call him in ten minutes."

→ drafts

User:
"Send."

→ sends


65. VOICE CONVERSATION MANAGER
------------------------------

Maintains:

- Current conversation
- Speaker state
- Current task
- Previous result
- Pronouns/context

Example:

"Find John's photo."

→ finds

"Send it to him."

→ understands "him" = John
and "it" = selected photo.


66. MULTIMODAL CONTEXT
----------------------

EUNICE can combine:

Voice
+
Text
+
Image
+
Video
+
Document
+
Location
+
Time
+
Notifications

Example:

User:
"What's wrong with this?"

→ User sends screenshot

EUNICE:
→ Vision
→ OCR
→ Understand
→ Explain


67. LOCAL SEARCH INDEX
----------------------

Unified index across:

- Photos
- Videos
- Files
- Documents
- Notes
- Messages where legally/platform-permitted
- Email metadata/content where permitted
- Research


68. OBSERVABILITY
-----------------

Monitor:

- Model latency
- RAM usage
- CPU
- Battery
- Tool failures
- Agent failures
- Model selection
- Background activity

This is essential for your low-power goal.


69. TESTING FRAMEWORK
---------------------

Test:

- Intent accuracy
- Tool selection
- Permission behavior
- Memory behavior
- Hallucinations
- False emergency detection
- Battery usage
- RAM usage
- Offline behavior
- Security
- Recovery
- Android version compatibility


70. MODEL BENCHMARK SYSTEM
--------------------------

Benchmark candidate models on YOUR tasks.

Measure:

- RAM
- Latency
- Battery
- Tool-call accuracy
- Context handling
- Reasoning
- Multilingual ability
- Hallucination
- Android performance

Don't choose a model only because its benchmark score is high.


============================================================
                 CORE ARCHITECTURE
============================================================

                    USER
                     │
             Voice / Text / Event
                     │
                     ▼
             ┌───────────────┐
             │ EUNICE CORE   │
             └───────┬───────┘
                     │
              Context Engine
                     │
              Intent Router
                     │
          ┌──────────┼──────────┐
          │          │          │
       Simple      Normal     Complex
          │          │          │
       Tool/API   Small LLM   Agent/LLM
          │          │          │
          └──────────┼──────────┘
                     │
              Permission Engine
                     │
                 Risk Engine
                     │
               Confirmation
                     │
                  Execute
                     │
                Verify Result
                     │
              Memory Decision
                     │
                  Response
                     │
                   USER


============================================================
                  AI MODEL STACK
============================================================

Speech
  ↓
STT

Text
  ↓
Small LLM
  ↓
Tool selection / reasoning

Documents
  ↓
OCR + Text extraction
  ↓
Embeddings
  ↓
RAG

Memory
  ↓
Embeddings
  ↓
Vector Index

Voice output
  ↓
TTS


============================================================
                YOUR MAIN TECHNOLOGY STACK
============================================================

Android:
- Kotlin
- Android SDK
- Jetpack
- Room
- WorkManager
- Android Services
- NotificationListenerService
- Media APIs
- Intent system
- Android Keystore
- Biometric APIs
- Storage Access Framework

AI:
- Gemma/Qwen small LLM
- Quantization
- llama.cpp / LiteRT / compatible runtime
- Embedding model
- Vision model
- STT
- TTS

Data:
- SQLite/Room
- Vector index
- Local file index
- Metadata database
- Encrypted storage

AI Architecture:
- Tool calling
- Agent orchestration
- RAG
- Memory system
- Context management
- Model routing
- Event-driven architecture

Security:
- Android permissions
- Keystore
- OAuth
- Encryption
- Risk engine
- Confirmation engine
- Audit logs

External:
- Email API
- Maps API/service
- Web search
- Browser
- Media services
- Other app APIs where available


============================================================
              MOST IMPORTANT DESIGN RULE
============================================================

DO NOT BUILD:

"One huge AI that controls the phone."

BUILD:

"One lightweight EUNICE core that coordinates
small specialized AI models, Android APIs,
tools, memory, agents and security."


The LLM is the BRAIN.

The Android APIs are the HANDS.

The STT/TTS are the EARS and VOICE.

The memory system is the MEMORY.

The tools are the SKILLS.

The event system is the NERVOUS SYSTEM.

The permission/risk system is the SAFETY BOUNDARY.

The EUNICE CORE is the COORDINATOR.


============================================================
                 V1 SUCCESS CONDITION
============================================================

EUNICE should be able to:

- Listen
- Understand
- Speak
- Read
- Search
- Remember selectively
- Forget selectively
- See
- Analyze
- Research
- Plan
- Use Android
- Use tools
- Monitor relevant events
- Proactively notify
- Ask before important actions
- Execute permitted actions
- Verify actions
- Learn user preferences
- Adapt to user behavior
- Work offline where possible
- Stay lightweight
- Stay private
- Remain under user control
============================================================



Yes, correct. For your architecture, you can group the requirements into 3 major systems:

Personal Assistant System
Knowledge System
Action System — where PrivateAgent can be reused.

For the Knowledge System, you don't need separate "RAG for research", "RAG for PDFs", "RAG for documents", etc. They can all be one Knowledge/RAG subsystem.

Now, if your goal is reuse existing open-source work instead of building everything from scratch, these are the components you should look for:

1. Knowledge System
Local RAG framework — documents, PDFs, notes, research, saved web information
Local embedding model — converts text/images into searchable vectors
Local vector store/index — semantic retrieval
Memory manager — decides what to save, temporary memory vs permanent memory, deletion/expiration
Document parser/extractor — PDF, DOCX, TXT, PPT, etc.
OCR — scanned PDFs, screenshots, images
Web research/search system — search → retrieve → extract → summarize → optionally save
Knowledge indexing system — continuously indexes permitted local information
Conversation memory/summarization — keeps useful context without storing entire conversations
Knowledge provenance/citation system — remembers where information came from
2. Personal Assistant System
Local LLM / small reasoning model
LLM inference runtime for Android
Speech-to-text
Text-to-speech
Wake-word detection
Intent/tool router
Agent/task orchestrator
Context-awareness engine
Attention/priority engine
Proactive notification engine
Personal behavior/learning system
Personal planner/task manager
Reminder/calendar integration
Conversation/personality layer
Memory-aware personalization
Model router — chooses small/large/vision model depending on task
Event-driven background system
Resource/model lifecycle manager — load/unload models to reduce RAM/battery
3. Action System

For this part, PrivateAgent can provide a large portion of the foundation:

Android Accessibility automation
Screen understanding
Tap/type/swipe/scroll
App launching
App interaction
Notification interaction
Call functionality
Messaging
Alarm
Media control
Android system controls
Tool execution
Multi-step task execution
Task recovery
Skill/task reuse

Then separately use native Android APIs where they're better than screen automation.

4. Multimodal System

This can sit across Personal Assistant + Knowledge:

Vision-language model
Image embedding/search
Face/person recognition
Image metadata/EXIF extraction
Video understanding
Video frame extraction
Image OCR
Audio transcription
Multimodal retrieval

This gives you:

"Find the photo of me with John near the beach."

instead of merely filename/date search.

5. Security & Control System

This is not optional for your idea:

Android permission manager
User approval/confirmation system
Risk classifier
Action policy engine
Encrypted local storage
Android Keystore
Credential/OAuth manager
Action audit/history
Undo/recovery
User-defined automation permissions
Emergency/safety rules
Data deletion/privacy controls

Your principle:

EUNICE can suggest.
EUNICE can prepare.
EUNICE can ask.
EUNICE can execute permitted low-risk tasks.

EUNICE does NOT become the authority over the user.
The simplified architecture you're actually looking for
                    EUNICE
                       │
                 ┌─────┴─────┐
                 │ EUNICE CORE│
                 └─────┬─────┘
                       │
          ┌────────────┼────────────┐
          ↓            ↓            ↓
      PERSONAL      KNOWLEDGE      ACTION
     ASSISTANT       SYSTEM        SYSTEM
          │            │            │
          │            │       PrivateAgent
          │            │            │
      Local LLM       RAG       Android APIs
      STT/TTS        Memory     Accessibility
      Context        Embedding  Screen control
      Attention      Documents   Apps
      Behavior       Research    Calls
      Planner        Gallery     Messages
      Proactive      Web         Media
          │            │            │
          └────────────┼────────────┘
                       ↓
                SECURITY/POLICY
                       ↓
                     USER


KNOWLEDGE RAG PRIORITY 1 — MUST STUDY
-----------------------

1. mem0-agent
2. advanced-web-researcher
3. foundational-rag-agent
4. light-rag-agent
5. docling-rag-agent
6. file-agent
7. smart-select-multi-tool-agent
8. local-ai-expert


PRIORITY 2 — VERY USEFUL
------------------------

9. agentic-rag-knowledge-graph
10. graphiti-agent
11. contextual-retrieval-n8n-agent
12. crawl4AI-agent-v2
13. multi-page-scraper-agent
14. general-researcher-agent
15. pydantic-ai-advanced-researcher
16. python-local-ai-agent


PRIORITY 3 — ARCHITECTURE REFERENCE
-----------------------------------

17. mcp-agent-army
18. simple-mcp-agent
19. pydantic-ai-mcp-agent
20. n8n-mcp-agent
21. claude-agent-sdk-demos
22. ai-agent-fundamentals
23. all-rag-strategies