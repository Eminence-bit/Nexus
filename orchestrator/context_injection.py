"""
Context injection module.

Provides enhanced context injection for LLM prompts including system context,
command history, and user preferences.
"""

import json
import logging
from typing import Dict, Any, List, Optional
from dataclasses import dataclass
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


@dataclass
class CommandHistoryEntry:
    """A command history entry."""
    timestamp: datetime
    command: str
    action: str
    success: bool
    execution_time_ms: float


@dataclass
class UserPreference:
    """A user preference entry."""
    key: str
    value: Any
    category: str
    last_updated: datetime


@dataclass
class EnhancedContext:
    """Enhanced context with system info, history, and preferences."""
    system_context: Dict[str, Any]
    recent_commands: List[CommandHistoryEntry]
    user_preferences: Dict[str, UserPreference]
    context_patterns: List[str]
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "system_context": self.system_context,
            "recent_commands": [
                {
                    "timestamp": cmd.timestamp.isoformat(),
                    "command": cmd.command,
                    "action": cmd.action,
                    "success": cmd.success,
                    "execution_time_ms": cmd.execution_time_ms
                }
                for cmd in self.recent_commands
            ],
            "user_preferences": {
                key: {
                    "value": pref.value,
                    "category": pref.category,
                    "last_updated": pref.last_updated.isoformat()
                }
                for key, pref in self.user_preferences.items()
            },
            "context_patterns": self.context_patterns
        }


class ContextInjector:
    """Handles context injection for LLM prompts."""
    
    def __init__(self, storage_client=None):
        """
        Initialize context injector.
        
        Args:
            storage_client: Storage client for accessing history and preferences
        """
        self.storage_client = storage_client
        self.logger = logging.getLogger(__name__)
        
        # Cache for frequently accessed data
        self._preferences_cache: Dict[str, UserPreference] = {}
        self._history_cache: List[CommandHistoryEntry] = []
        self._cache_timestamp = datetime.now()
        self._cache_ttl = timedelta(minutes=5)
    
    async def build_enhanced_context(
        self, 
        system_context: Dict[str, Any],
        include_history: bool = True,
        include_preferences: bool = True,
        history_limit: int = 10
    ) -> EnhancedContext:
        """
        Build enhanced context with system info, history, and preferences.
        
        Args:
            system_context: Current system context
            include_history: Whether to include command history
            include_preferences: Whether to include user preferences
            history_limit: Maximum number of history entries to include
            
        Returns:
            EnhancedContext with all available context information
        """
        try:
            # Get recent command history
            recent_commands = []
            if include_history and self.storage_client:
                recent_commands = await self._get_recent_commands(history_limit)
            
            # Get user preferences
            user_preferences = {}
            if include_preferences and self.storage_client:
                user_preferences = await self._get_user_preferences()
            
            # Extract context patterns from history and current context
            context_patterns = self._extract_context_patterns(
                system_context, recent_commands
            )
            
            return EnhancedContext(
                system_context=system_context,
                recent_commands=recent_commands,
                user_preferences=user_preferences,
                context_patterns=context_patterns
            )
            
        except Exception as e:
            self.logger.error(f"Failed to build enhanced context: {e}")
            # Return minimal context on error
            return EnhancedContext(
                system_context=system_context,
                recent_commands=[],
                user_preferences={},
                context_patterns=[]
            )
    
    def build_enhanced_system_prompt(
        self, 
        enhanced_context: EnhancedContext,
        base_prompt: Optional[str] = None
    ) -> str:
        """
        Build enhanced system prompt with injected context.
        
        Args:
            enhanced_context: Enhanced context with all information
            base_prompt: Base system prompt to enhance (optional)
            
        Returns:
            Enhanced system prompt with injected context
        """
        if base_prompt is None:
            base_prompt = self._get_default_system_prompt()
        
        # Build context sections
        context_sections = []
        
        # System context section
        if enhanced_context.system_context:
            context_sections.append(self._build_system_context_section(
                enhanced_context.system_context
            ))
        
        # Command history section
        if enhanced_context.recent_commands:
            context_sections.append(self._build_history_section(
                enhanced_context.recent_commands
            ))
        
        # User preferences section
        if enhanced_context.user_preferences:
            context_sections.append(self._build_preferences_section(
                enhanced_context.user_preferences
            ))
        
        # Context patterns section
        if enhanced_context.context_patterns:
            context_sections.append(self._build_patterns_section(
                enhanced_context.context_patterns
            ))
        
        # Combine all sections
        enhanced_prompt = base_prompt
        if context_sections:
            context_text = "\n\n".join(context_sections)
            enhanced_prompt = f"{base_prompt}\n\n{context_text}"
        
        return enhanced_prompt
    
    async def _get_recent_commands(self, limit: int) -> List[CommandHistoryEntry]:
        """Get recent command history from storage."""
        try:
            # Check cache first
            if (datetime.now() - self._cache_timestamp) < self._cache_ttl:
                return self._history_cache[:limit]
            
            # Fetch from storage
            if hasattr(self.storage_client, 'get_history'):
                history_records = await self.storage_client.get_history(limit)
                
                commands = []
                for record in history_records:
                    try:
                        # Convert storage record to CommandHistoryEntry
                        commands.append(CommandHistoryEntry(
                            timestamp=record.timestamp if hasattr(record, 'timestamp') else datetime.now(),
                            command=record.command if hasattr(record, 'command') else str(record),
                            action=getattr(record, 'action', 'unknown'),
                            success=getattr(record, 'success', True),
                            execution_time_ms=getattr(record, 'execution_time_us', 0) / 1000.0
                        ))
                    except Exception as e:
                        self.logger.warning(f"Failed to parse history record: {e}")
                        continue
                
                # Update cache
                self._history_cache = commands
                self._cache_timestamp = datetime.now()
                
                return commands[:limit]
            
        except Exception as e:
            self.logger.error(f"Failed to get command history: {e}")
        
        return []
    
    async def _get_user_preferences(self) -> Dict[str, UserPreference]:
        """Get user preferences from storage."""
        try:
            # Check cache first
            if (datetime.now() - self._cache_timestamp) < self._cache_ttl:
                return self._preferences_cache
            
            # Fetch from storage
            if hasattr(self.storage_client, 'get_all_preferences'):
                prefs_data = await self.storage_client.get_all_preferences()
            elif hasattr(self.storage_client, 'get_preference'):
                # Try to get common preference keys
                common_keys = [
                    'preferred_editor', 'default_browser', 'coding_style',
                    'email_signature', 'work_hours', 'timezone',
                    'notification_preferences', 'automation_level'
                ]
                prefs_data = {}
                for key in common_keys:
                    try:
                        value = await self.storage_client.get_preference(key)
                        if value is not None:
                            prefs_data[key] = value
                    except Exception:
                        continue
            else:
                prefs_data = {}
            
            # Convert to UserPreference objects
            preferences = {}
            for key, value in prefs_data.items():
                try:
                    if isinstance(value, dict) and 'value' in value:
                        # Structured preference
                        preferences[key] = UserPreference(
                            key=key,
                            value=value['value'],
                            category=value.get('category', 'general'),
                            last_updated=datetime.fromisoformat(
                                value.get('last_updated', datetime.now().isoformat())
                            )
                        )
                    else:
                        # Simple preference
                        preferences[key] = UserPreference(
                            key=key,
                            value=value,
                            category='general',
                            last_updated=datetime.now()
                        )
                except Exception as e:
                    self.logger.warning(f"Failed to parse preference {key}: {e}")
                    continue
            
            # Update cache
            self._preferences_cache = preferences
            self._cache_timestamp = datetime.now()
            
            return preferences
            
        except Exception as e:
            self.logger.error(f"Failed to get user preferences: {e}")
        
        return {}
    
    def _extract_context_patterns(
        self, 
        system_context: Dict[str, Any],
        recent_commands: List[CommandHistoryEntry]
    ) -> List[str]:
        """Extract patterns from context and history."""
        patterns = []
        
        try:
            # Extract patterns from current context
            active_window = system_context.get('active_window', '')
            process = system_context.get('process', '')
            working_dir = system_context.get('working_dir', '')
            
            if active_window:
                if 'code' in active_window.lower() or 'visual studio' in active_window.lower():
                    patterns.append("Currently in code editor - likely working on development tasks")
                elif 'browser' in active_window.lower() or 'chrome' in active_window.lower():
                    patterns.append("Currently in web browser - may need web-related assistance")
                elif 'terminal' in active_window.lower() or 'cmd' in active_window.lower():
                    patterns.append("Currently in terminal - likely executing system commands")
            
            if working_dir:
                if 'project' in working_dir.lower() or 'src' in working_dir.lower():
                    patterns.append("Working in project directory - development context")
                elif 'documents' in working_dir.lower():
                    patterns.append("Working in documents - file management context")
            
            # Extract patterns from recent commands
            if recent_commands:
                recent_actions = [cmd.action for cmd in recent_commands[-5:]]
                action_counts = {}
                for action in recent_actions:
                    action_counts[action] = action_counts.get(action, 0) + 1
                
                most_common = max(action_counts.items(), key=lambda x: x[1], default=(None, 0))
                if most_common[1] >= 2:
                    patterns.append(f"Recently performing {most_common[0]} actions frequently")
                
                # Check for time-based patterns
                now = datetime.now()
                recent_time_window = now - timedelta(minutes=30)
                recent_in_window = [
                    cmd for cmd in recent_commands 
                    if cmd.timestamp > recent_time_window
                ]
                
                if len(recent_in_window) >= 3:
                    patterns.append("High activity in the last 30 minutes - user is actively working")
        
        except Exception as e:
            self.logger.warning(f"Failed to extract context patterns: {e}")
        
        return patterns
    
    def _build_system_context_section(self, system_context: Dict[str, Any]) -> str:
        """Build system context section for prompt."""
        active_window = system_context.get('active_window', 'Unknown')
        process = system_context.get('process', 'Unknown')
        working_dir = system_context.get('working_dir', 'Unknown')
        clipboard = system_context.get('clipboard', 'Empty')
        
        # Truncate clipboard for prompt
        if len(clipboard) > 100:
            clipboard = clipboard[:100] + "..."
        
        return f"""CURRENT SYSTEM CONTEXT:
- Active Window: {active_window}
- Process: {process}
- Working Directory: {working_dir}
- Clipboard: {clipboard}"""
    
    def _build_history_section(self, recent_commands: List[CommandHistoryEntry]) -> str:
        """Build command history section for prompt."""
        if not recent_commands:
            return ""
        
        history_lines = ["RECENT COMMAND HISTORY:"]
        for i, cmd in enumerate(recent_commands[-5:], 1):  # Last 5 commands
            status = "✓" if cmd.success else "✗"
            time_str = cmd.timestamp.strftime("%H:%M")
            history_lines.append(
                f"{i}. [{time_str}] {status} '{cmd.command}' → {cmd.action} "
                f"({cmd.execution_time_ms:.1f}ms)"
            )
        
        return "\n".join(history_lines)
    
    def _build_preferences_section(self, user_preferences: Dict[str, UserPreference]) -> str:
        """Build user preferences section for prompt."""
        if not user_preferences:
            return ""
        
        pref_lines = ["USER PREFERENCES:"]
        
        # Group preferences by category
        categories = {}
        for pref in user_preferences.values():
            if pref.category not in categories:
                categories[pref.category] = []
            categories[pref.category].append(pref)
        
        for category, prefs in categories.items():
            if category != 'general':
                pref_lines.append(f"  {category.title()}:")
            
            for pref in prefs[:3]:  # Limit to 3 per category
                indent = "    " if category != 'general' else "  "
                pref_lines.append(f"{indent}- {pref.key}: {pref.value}")
        
        return "\n".join(pref_lines)
    
    def _build_patterns_section(self, context_patterns: List[str]) -> str:
        """Build context patterns section for prompt."""
        if not context_patterns:
            return ""
        
        pattern_lines = ["CONTEXT PATTERNS:"]
        for pattern in context_patterns[:3]:  # Limit to 3 patterns
            pattern_lines.append(f"- {pattern}")
        
        return "\n".join(pattern_lines)
    
    def _get_default_system_prompt(self) -> str:
        """Get default system prompt."""
        return """You are Nexus, a personal assistant. Interpret user commands and return structured responses in JSON format.

You must return your interpretation as valid JSON with these exact fields:
{
    "action": "the primary action to take",
    "parameters": {"key": "value pairs for any parameters needed"},
    "confidence": 0.8,
    "reasoning": "brief explanation of your interpretation"
}

Valid actions include: execute_command, open_file, send_email, organize_files, search_web, etc."""
    
    def clear_cache(self) -> None:
        """Clear the internal cache."""
        self._preferences_cache.clear()
        self._history_cache.clear()
        self._cache_timestamp = datetime.now() - self._cache_ttl
        self.logger.debug("Context injection cache cleared")
    
    def set_cache_ttl(self, minutes: int) -> None:
        """Set cache TTL in minutes."""
        self._cache_ttl = timedelta(minutes=minutes)
        self.logger.info(f"Context injection cache TTL set to {minutes} minutes")