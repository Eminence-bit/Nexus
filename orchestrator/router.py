"""
Command router module.

Provides rule-based command routing with LLM fallback for intelligent
command interpretation.
"""

import re
import difflib
import time
import logging
from typing import Optional, List, Dict, Any, Union, OrderedDict
from dataclasses import dataclass
from functools import lru_cache
from enum import Enum
from collections import OrderedDict


class MatchType(Enum):
    """Types of pattern matching supported."""
    EXACT = "exact"
    REGEX = "regex"
    FUZZY = "fuzzy"


class LRUCache:
    """
    Least Recently Used (LRU) cache implementation.
    
    This cache maintains command → action mappings with automatic eviction
    of least recently used entries when the size limit is exceeded.
    """
    
    def __init__(self, max_size: int = 1000):
        """
        Initialize LRU cache.
        
        Args:
            max_size: Maximum number of entries to store
        """
        self.max_size = max_size
        self._cache: OrderedDict[str, Any] = OrderedDict()
    
    def get(self, key: str) -> Optional[Any]:
        """
        Get value from cache and mark as recently used.
        
        Args:
            key: Cache key to retrieve
            
        Returns:
            Cached value or None if not found
        """
        if key not in self._cache:
            return None
        
        # Move to end (most recently used)
        value = self._cache.pop(key)
        self._cache[key] = value
        return value
    
    def set(self, key: str, value: Any) -> None:
        """
        Set value in cache.
        
        Args:
            key: Cache key
            value: Value to cache
        """
        if key in self._cache:
            # Update existing entry and move to end
            self._cache.pop(key)
        elif len(self._cache) >= self.max_size:
            # Remove least recently used (first item)
            self._cache.popitem(last=False)
        
        # Add new entry at end (most recently used)
        self._cache[key] = value
    
    def invalidate(self, key: str) -> bool:
        """
        Remove specific key from cache.
        
        Args:
            key: Cache key to remove
            
        Returns:
            True if key was found and removed, False otherwise
        """
        if key in self._cache:
            del self._cache[key]
            return True
        return False
    
    def clear(self) -> None:
        """Clear all entries from cache."""
        self._cache.clear()
    
    def size(self) -> int:
        """Get current cache size."""
        return len(self._cache)
    
    def keys(self) -> List[str]:
        """Get all cache keys in LRU order (least to most recent)."""
        return list(self._cache.keys())


@dataclass
class CommandRule:
    """A rule for matching commands."""
    pattern: str
    action: str
    priority: int = 0
    match_type: MatchType = MatchType.EXACT
    fuzzy_threshold: float = 0.8  # For fuzzy matching (0.0-1.0)
    case_sensitive: bool = False

    def matches(self, cmd: str) -> bool:
        """
        Check if this rule matches the command.
        
        Args:
            cmd: The command string to match against
            
        Returns:
            True if the rule matches, False otherwise
        """
        if self.match_type == MatchType.EXACT:
            return self._exact_match(cmd)
        elif self.match_type == MatchType.REGEX:
            return self._regex_match(cmd)
        elif self.match_type == MatchType.FUZZY:
            return self._fuzzy_match(cmd)
        else:
            return False

    def _exact_match(self, cmd: str) -> bool:
        """Perform exact string matching."""
        pattern = self.pattern if self.case_sensitive else self.pattern.lower()
        command = cmd if self.case_sensitive else cmd.lower()
        return pattern in command

    def _regex_match(self, cmd: str) -> bool:
        """Perform regex pattern matching."""
        try:
            flags = 0 if self.case_sensitive else re.IGNORECASE
            return bool(re.search(self.pattern, cmd, flags))
        except re.error:
            # Invalid regex pattern, fall back to exact match
            return self._exact_match(cmd)

    def _fuzzy_match(self, cmd: str) -> bool:
        """Perform fuzzy string matching using sequence similarity."""
        pattern = self.pattern if self.case_sensitive else self.pattern.lower()
        command = cmd if self.case_sensitive else cmd.lower()
        
        # Quick exact match check first
        if pattern in command:
            return True
        
        # For very different lengths, skip expensive calculation
        len_diff = abs(len(pattern) - len(command))
        if len_diff > len(pattern) * (1 - self.fuzzy_threshold):
            return False
        
        # Use difflib.SequenceMatcher for fuzzy matching
        similarity = difflib.SequenceMatcher(None, pattern, command).ratio()
        return similarity >= self.fuzzy_threshold

    def get_match_score(self, cmd: str) -> float:
        """
        Get a match score for ranking purposes.
        
        Args:
            cmd: The command string to score
            
        Returns:
            Match score (0.0-1.0), higher is better
        """
        if not self.matches(cmd):
            return 0.0
            
        if self.match_type == MatchType.EXACT:
            # Exact matches get full score
            return 1.0
        elif self.match_type == MatchType.REGEX:
            # Regex matches get high score
            return 0.9
        elif self.match_type == MatchType.FUZZY:
            # Return actual fuzzy similarity score
            pattern = self.pattern if self.case_sensitive else self.pattern.lower()
            command = cmd if self.case_sensitive else cmd.lower()
            return difflib.SequenceMatcher(None, pattern, command).ratio()
        else:
            return 0.0


@dataclass
class CommandResult:
    """Result of command routing."""
    success: bool
    action: str
    message: str
    execution_time_us: int = 0

    @classmethod
    def unknown(cls, cmd: str) -> "CommandResult":
        """Create an unknown command result."""
        return cls(
            success=False,
            action="unknown",
            message=f"Unknown command: {cmd}"
        )


class CommandRouter:
    """Routes commands using rules and LLM fallback."""

    def __init__(self):
        self.rules: List[CommandRule] = []
        self.llm: Optional[Any] = None
        self._cache: LRUCache = LRUCache(max_size=1000)  # LRU cache for command interpretations
        self._match_cache: Dict[str, Optional[CommandRule]] = {}  # Cache for rule matching
        self.logger = logging.getLogger(__name__)

    async def route(self, cmd: str, context: Dict[str, Any]) -> CommandResult:
        """
        Route a command to the appropriate action.

        This method implements the core routing logic:
        1. Try rule matching first (fast path)
        2. Fall back to LLM on no match (slow path)
        3. Log routing decisions

        Args:
            cmd: The command string
            context: System context dictionary

        Returns:
            CommandResult with routing decision
        """
        start_time = time.perf_counter()
        
        self.logger.info(f"Routing command: '{cmd}'")
        
        # Try rule matching first (fast path)
        rule = self.match_rule(cmd)
        if rule:
            self.logger.info(f"Rule matched: pattern='{rule.pattern}', action='{rule.action}', priority={rule.priority}")
            result = await self.execute_rule(rule, cmd, context)
            
            # Log execution time
            execution_time_us = int((time.perf_counter() - start_time) * 1_000_000)
            result.execution_time_us = execution_time_us
            self.logger.info(f"Rule execution completed in {execution_time_us}μs")
            
            return result

        self.logger.info("No rule matched, checking cache")
        
        # Check cache for previous LLM interpretations
        cached = self._get_cached(cmd)
        if cached:
            self.logger.info("Found cached interpretation")
            result = await self.execute_cached(cached, context)
            
            # Log execution time
            execution_time_us = int((time.perf_counter() - start_time) * 1_000_000)
            result.execution_time_us = execution_time_us
            self.logger.info(f"Cached execution completed in {execution_time_us}μs")
            
            return result

        self.logger.info("No cache hit, falling back to LLM")
        
        # LLM fallback (slow path)
        if self.llm:
            self.logger.info(f"Invoking LLM for command interpretation")
            try:
                result = await self.llm.interpret(cmd, context)
                
                # Cache the result for future use
                self._cache_result(cmd, result)
                
                # Log execution time
                execution_time_us = int((time.perf_counter() - start_time) * 1_000_000)
                result.execution_time_us = execution_time_us
                self.logger.info(f"LLM interpretation completed in {execution_time_us}μs")
                
                return result
            except Exception as e:
                self.logger.error(f"LLM interpretation failed: {e}")
                # Fall through to unknown command
        else:
            self.logger.warning("No LLM configured for fallback")

        # No rule, no cache, no LLM - return unknown
        self.logger.warning(f"Command could not be routed: '{cmd}'")
        result = CommandResult.unknown(cmd)
        result.execution_time_us = int((time.perf_counter() - start_time) * 1_000_000)
        
        return result

    def match_rule(self, cmd: str) -> Optional[CommandRule]:
        """
        Match command against rules using priority and match quality.
        
        Args:
            cmd: The command string to match
            
        Returns:
            The best matching rule, or None if no rules match
        """
        # Check cache first
        if cmd in self._match_cache:
            return self._match_cache[cmd]
        
        best_rule = None
        best_score = 0.0
        best_priority = -1
        
        # Sort rules by priority once for efficiency
        sorted_rules = sorted(self.rules, key=lambda r: r.priority, reverse=True)
        
        # Early termination: if we find a perfect match with highest priority, return immediately
        for rule in sorted_rules:
            # Skip rules with lower priority if we already have a good match
            if best_rule and rule.priority < best_priority:
                # Only continue if this rule could potentially have a better score
                if rule.priority == best_priority or best_score < 1.0:
                    pass  # Continue checking
                else:
                    break  # Early termination
            
            if rule.matches(cmd):
                score = rule.get_match_score(cmd)
                
                # Perfect match with high priority - return immediately
                if score == 1.0 and rule.priority >= best_priority:
                    self._match_cache[cmd] = rule
                    return rule
                
                # Better match found
                if (rule.priority > best_priority or 
                    (rule.priority == best_priority and score > best_score)):
                    best_rule = rule
                    best_score = score
                    best_priority = rule.priority
        
        # Cache the result
        self._match_cache[cmd] = best_rule
        
        # Limit cache size
        if len(self._match_cache) > 1000:
            # Remove oldest entry
            oldest_key = next(iter(self._match_cache))
            del self._match_cache[oldest_key]
        
        return best_rule

    def add_rule(
        self, 
        pattern: str, 
        action: str, 
        priority: int = 0,
        match_type: Union[MatchType, str] = MatchType.EXACT,
        fuzzy_threshold: float = 0.8,
        case_sensitive: bool = False
    ) -> None:
        """
        Add a new command rule.
        
        Args:
            pattern: The pattern to match against
            action: The action to execute when matched
            priority: Rule priority (higher = more important)
            match_type: Type of matching (exact, regex, fuzzy)
            fuzzy_threshold: Threshold for fuzzy matching (0.0-1.0)
            case_sensitive: Whether matching should be case sensitive
        """
        if isinstance(match_type, str):
            match_type = MatchType(match_type)
            
        rule = CommandRule(
            pattern=pattern,
            action=action,
            priority=priority,
            match_type=match_type,
            fuzzy_threshold=fuzzy_threshold,
            case_sensitive=case_sensitive
        )
        self.rules.append(rule)
        
        # Clear match cache when rules change
        self._match_cache.clear()

    def remove_rule(self, pattern: str, action: str) -> bool:
        """
        Remove a rule by pattern and action.
        
        Args:
            pattern: The pattern of the rule to remove
            action: The action of the rule to remove
            
        Returns:
            True if rule was found and removed, False otherwise
        """
        for i, rule in enumerate(self.rules):
            if rule.pattern == pattern and rule.action == action:
                del self.rules[i]
                # Clear match cache when rules change
                self._match_cache.clear()
                return True
        return False

    def get_rules(self) -> List[CommandRule]:
        """Get all rules sorted by priority."""
        return sorted(self.rules, key=lambda r: r.priority, reverse=True)

    def clear_rules(self) -> None:
        """Remove all rules."""
        self.rules.clear()
        # Clear match cache when rules change
        self._match_cache.clear()

    async def execute_rule(
        self, rule: CommandRule, cmd: str, context: Dict[str, Any]
    ) -> CommandResult:
        """
        Execute a matched rule.
        
        Args:
            rule: The matched command rule
            cmd: The original command string
            context: System context dictionary
            
        Returns:
            CommandResult with execution details
        """
        try:
            self.logger.debug(f"Executing rule: {rule.pattern} -> {rule.action}")
            
            # For now, return a successful result indicating the rule was matched
            # In a full implementation, this would dispatch to the actual action handler
            return CommandResult(
                success=True,
                action=rule.action,
                message=f"Rule executed: '{rule.pattern}' -> '{rule.action}'"
            )
        except Exception as e:
            self.logger.error(f"Rule execution failed: {e}")
            return CommandResult(
                success=False,
                action=rule.action,
                message=f"Rule execution failed: {e}"
            )

    async def execute_cached(
        self, cached: Any, context: Dict[str, Any]
    ) -> CommandResult:
        """
        Execute a cached command interpretation.
        
        Args:
            cached: The cached command result
            context: System context dictionary
            
        Returns:
            CommandResult with execution details
        """
        try:
            self.logger.debug("Executing cached command interpretation")
            
            # If cached result is already a CommandResult, return it
            if isinstance(cached, CommandResult):
                return cached
            
            # Otherwise, create a new result indicating cache hit
            return CommandResult(
                success=True,
                action="cached",
                message="Executed from cache"
            )
        except Exception as e:
            self.logger.error(f"Cached execution failed: {e}")
            return CommandResult(
                success=False,
                action="cached",
                message=f"Cached execution failed: {e}"
            )

    def set_llm(self, llm_client: Any) -> None:
        """
        Set the LLM client for fallback command interpretation.
        
        Args:
            llm_client: An LLM client implementing the interpret method
        """
        self.llm = llm_client
        self.logger.info(f"LLM client configured: {type(llm_client).__name__}")

    def get_routing_stats(self) -> Dict[str, Any]:
        """
        Get routing statistics.
        
        Returns:
            Dictionary with routing statistics
        """
        return {
            "rules_count": len(self.rules),
            "cache_stats": self.get_cache_stats(),
            "match_cache_size": len(self._match_cache),
            "llm_configured": self.llm is not None
        }

    def _get_cached(self, cmd: str) -> Optional[Any]:
        """Get cached command interpretation."""
        return self._cache.get(cmd)

    def _cache_result(self, cmd: str, result: CommandResult) -> None:
        """Cache a command result using LRU eviction policy."""
        self._cache.set(cmd, result)
    
    def invalidate_cache(self, cmd: str) -> bool:
        """
        Invalidate a specific command from cache.
        
        Args:
            cmd: Command to remove from cache
            
        Returns:
            True if command was found and removed, False otherwise
        """
        return self._cache.invalidate(cmd)
    
    def clear_cache(self) -> None:
        """Clear all cached command interpretations."""
        self._cache.clear()
    
    def get_cache_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics.
        
        Returns:
            Dictionary with cache size and keys
        """
        return {
            "size": self._cache.size(),
            "max_size": self._cache.max_size,
            "keys": self._cache.keys()
        }
