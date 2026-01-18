# Nexus - High-Performance Personal Assistant

## 🎯 What is Nexus?

**Nexus** is your personal system-level operator - a high-performance, local-first AI assistant deeply integrated into Windows. It's designed for **control, speed, and leverage** rather than polish or novelty.

Nexus is not a chatbot. It's a **connection point** between you and your system that understands context, executes actions, and reduces friction.

## 📊 Performance Targets

| Metric | Target |
|--------|--------|
| **Idle RAM** | <10 MB |
| **Idle CPU** | <0.1% |
| **Hotkey Response** | <10 ms |
| **Context Capture** | <5 ms |
| **Startup Time** | <500 ms |

## 🏗️ Architecture

**Hybrid Rust + Python:**
- **Rust Core** (5-10MB) - Hotkey, context, input, storage, execution
- **Python Orchestrator** - LLM, workflows, email, files, IDE automation
- **PyO3 Bridge** - Zero-copy communication

## 📁 Specification Documents

### Core Documents
- **requirements.md** - 16 detailed requirements
- **design.md** - Complete architecture (copy from high-performance-assistant)
- **tasks.md** - 21 implementation tasks (copy from high-performance-assistant)
- **GETTING_STARTED.md** - Setup guide (copy from high-performance-assistant)

### Quick Links
All documents are in `.kiro/specs/nexus/`

## 🚀 Quick Start

1. Read `GETTING_STARTED.md` for setup
2. Review `design.md` for architecture
3. Start with Task 1.1 in `tasks.md`

## 🎯 Key Features

### Performance
- Event-driven (0% CPU idle)
- Parallel execution (Tokio async)
- Memory-mapped storage
- Native Win32 integration

### Intelligence
- LLM-powered (OpenAI, Anthropic, local)
- Rule-based shortcuts
- Context-aware decisions
- Learns preferences

### Automation
- Email (SMTP, Gmail API)
- File organization (AI-powered)
- IDE automation (Kiro, VS Code)
- Custom Python plugins

## 📖 Philosophy

From the project outline:
- **Control > Convenience**
- **Deterministic systems > Probabilistic magic**
- **Automation > Interaction**
- **Local-first** with optional cloud
- **Silent efficiency** by default

## 🎬 Next Steps

1. **Copy design.md, tasks.md, GETTING_STARTED.md** from `.kiro/specs/high-performance-assistant/`
2. **Find/replace** "Personal Assistant" → "Nexus" in all files
3. **Delete** old spec folders
4. **Start** implementing Task 1.1

---

**Nexus** - Your system-level operator. Fast. Intelligent. Yours.
