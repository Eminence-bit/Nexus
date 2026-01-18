"""
LLM integration module.

Provides abstraction over multiple LLM providers (OpenAI, Anthropic, local models).
"""

import asyncio
import json
import logging
import time
import hashlib
from typing import Optional, Dict, Any, List, Union
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum

try:
    from .context_injection import ContextInjector, EnhancedContext
except ImportError:
    from context_injection import ContextInjector, EnhancedContext

logger = logging.getLogger(__name__)


class LLMProvider(Enum):
    """Supported LLM providers."""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    LOCAL = "local"
    OLLAMA_CLOUD = "ollama_cloud"
    OPENROUTER = "openrouter"
    GROQ = "groq"


@dataclass
class LLMResponse:
    """Response from an LLM."""
    content: str
    provider: str
    model: str
    tokens_used: int
    cost_estimate: float
    response_time_ms: float


@dataclass
class CommandInterpretation:
    """Interpretation of a user command."""
    action: str
    parameters: Dict[str, Any]
    confidence: float
    reasoning: str


@dataclass
class CacheEntry:
    """Cache entry with TTL and metadata."""
    interpretation: CommandInterpretation
    timestamp: float
    ttl_seconds: int
    provider: str
    model: str
    tokens_saved: int
    cost_saved: float
    
    def is_expired(self) -> bool:
        """Check if cache entry has expired."""
        return time.time() > (self.timestamp + self.ttl_seconds)


@dataclass
class CacheStats:
    """Statistics for cache performance."""
    total_requests: int = 0
    cache_hits: int = 0
    cache_misses: int = 0
    total_tokens_saved: int = 0
    total_cost_saved: float = 0.0
    
    @property
    def hit_rate(self) -> float:
        """Calculate cache hit rate."""
        if self.total_requests == 0:
            return 0.0
        return self.cache_hits / self.total_requests
    
    @property
    def miss_rate(self) -> float:
        """Calculate cache miss rate."""
        return 1.0 - self.hit_rate


@dataclass
class UsageStats:
    """Detailed usage statistics for an LLM provider."""
    provider_name: str
    model: str
    
    # Request tracking
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    
    # Token tracking
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_tokens: int = 0
    
    # Cost tracking
    total_cost: float = 0.0
    estimated_cost: float = 0.0
    
    # Performance tracking
    total_response_time_ms: float = 0.0
    min_response_time_ms: float = float('inf')
    max_response_time_ms: float = 0.0
    
    # Session tracking
    session_start_time: float = 0.0
    last_request_time: float = 0.0
    
    @property
    def success_rate(self) -> float:
        """Calculate success rate."""
        if self.total_requests == 0:
            return 0.0
        return self.successful_requests / self.total_requests
    
    @property
    def failure_rate(self) -> float:
        """Calculate failure rate."""
        return 1.0 - self.success_rate
    
    @property
    def avg_response_time_ms(self) -> float:
        """Calculate average response time."""
        if self.successful_requests == 0:
            return 0.0
        return self.total_response_time_ms / self.successful_requests
    
    @property
    def avg_tokens_per_request(self) -> float:
        """Calculate average tokens per request."""
        if self.successful_requests == 0:
            return 0.0
        return self.total_tokens / self.successful_requests
    
    @property
    def avg_cost_per_request(self) -> float:
        """Calculate average cost per request."""
        if self.successful_requests == 0:
            return 0.0
        return self.total_cost / self.successful_requests
    
    @property
    def tokens_per_second(self) -> float:
        """Calculate tokens per second throughput."""
        if self.total_response_time_ms == 0:
            return 0.0
        return (self.total_tokens * 1000) / self.total_response_time_ms
    
    def update_request_stats(self, success: bool, response_time_ms: float, 
                           input_tokens: int = 0, output_tokens: int = 0, cost: float = 0.0) -> None:
        """Update statistics for a request."""
        import time
        
        self.total_requests += 1
        self.last_request_time = time.time()
        
        if self.session_start_time == 0.0:
            self.session_start_time = self.last_request_time
        
        if success:
            self.successful_requests += 1
            self.total_response_time_ms += response_time_ms
            self.min_response_time_ms = min(self.min_response_time_ms, response_time_ms)
            self.max_response_time_ms = max(self.max_response_time_ms, response_time_ms)
            
            self.total_input_tokens += input_tokens
            self.total_output_tokens += output_tokens
            self.total_tokens += input_tokens + output_tokens
            self.total_cost += cost
        else:
            self.failed_requests += 1
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "provider_name": self.provider_name,
            "model": self.model,
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "success_rate": self.success_rate,
            "failure_rate": self.failure_rate,
            "total_input_tokens": self.total_input_tokens,
            "total_output_tokens": self.total_output_tokens,
            "total_tokens": self.total_tokens,
            "total_cost": self.total_cost,
            "estimated_cost": self.estimated_cost,
            "avg_response_time_ms": self.avg_response_time_ms,
            "min_response_time_ms": self.min_response_time_ms if self.min_response_time_ms != float('inf') else 0.0,
            "max_response_time_ms": self.max_response_time_ms,
            "avg_tokens_per_request": self.avg_tokens_per_request,
            "avg_cost_per_request": self.avg_cost_per_request,
            "tokens_per_second": self.tokens_per_second,
            "session_start_time": self.session_start_time,
            "last_request_time": self.last_request_time,
        }


class LLMError(Exception):
    """Base exception for LLM-related errors."""
    pass


class LLMProviderError(LLMError):
    """Exception raised when an LLM provider fails."""
    def __init__(self, provider: str, message: str, original_error: Optional[Exception] = None):
        self.provider = provider
        self.original_error = original_error
        super().__init__(f"{provider}: {message}")


class LLMClient(ABC):
    """Abstract base class for LLM clients."""

    def __init__(self, provider: LLMProvider, model: str):
        self.provider = provider
        self.model = model
        self.is_available = True
        self.error_count = 0
        self.max_errors = 3
        self.context_injector: Optional[ContextInjector] = None

    @abstractmethod
    async def interpret(self, cmd: str, context: Dict[str, Any]) -> CommandInterpretation:
        """Interpret a command with context."""
        pass

    @abstractmethod
    async def generate(self, prompt: str, **kwargs) -> LLMResponse:
        """Generate text from a prompt."""
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """Check if the provider is healthy."""
        pass

    def set_context_injector(self, context_injector: ContextInjector) -> None:
        """Set the context injector for enhanced prompts."""
        self.context_injector = context_injector
        logger.info(f"Context injector set for {self.provider.value}")

    async def _build_enhanced_system_prompt(self, context: Dict[str, Any]) -> str:
        """Build enhanced system prompt with context injection."""
        if self.context_injector:
            try:
                # Build enhanced context with history and preferences
                enhanced_context = await self.context_injector.build_enhanced_context(
                    system_context=context,
                    include_history=True,
                    include_preferences=True,
                    history_limit=10
                )
                
                # Build enhanced system prompt
                return self.context_injector.build_enhanced_system_prompt(enhanced_context)
                
            except Exception as e:
                logger.warning(f"Failed to build enhanced context, falling back to basic: {e}")
                return self._build_basic_system_prompt(context)
        else:
            return self._build_basic_system_prompt(context)

    def _build_basic_system_prompt(self, context: Dict[str, Any]) -> str:
        """Build basic system prompt without context injection."""
        return f"""You are Nexus, a personal assistant. Interpret user commands and return structured responses in JSON format.

Current context:
- Active window: {context.get('active_window', 'Unknown')}
- Process: {context.get('process', 'Unknown')}
- Working directory: {context.get('working_dir', 'Unknown')}
- Clipboard: {context.get('clipboard', 'Empty')[:100]}...

You must return your interpretation as valid JSON with these exact fields:
{{
    "action": "the primary action to take",
    "parameters": {{"key": "value pairs for any parameters needed"}},
    "confidence": 0.8,
    "reasoning": "brief explanation of your interpretation"
}}

Valid actions include: execute_command, open_file, send_email, organize_files, search_web, etc."""

    def mark_error(self, error: Exception) -> None:
        """Mark an error for this provider."""
        self.error_count += 1
        if self.error_count >= self.max_errors:
            self.is_available = False
            logger.warning(f"Provider {self.provider.value} marked as unavailable after {self.error_count} errors")

    def reset_errors(self) -> None:
        """Reset error count and mark as available."""
        self.error_count = 0
        self.is_available = True


class OpenAIClient(LLMClient):
    """OpenAI API client."""

    def __init__(self, api_key: str, model: str = "gpt-4"):
        super().__init__(LLMProvider.OPENAI, model)
        self.api_key = api_key
        self.base_url = "https://api.openai.com/v1"
        
        # Initialize OpenAI client
        try:
            import openai
            self.client = openai.AsyncOpenAI(api_key=api_key)
        except ImportError:
            raise LLMProviderError(self.provider.value, "OpenAI SDK not installed. Run: pip install openai")
        
        # Token costs per 1K tokens (approximate, updated for 2024)
        self.token_costs = {
            "gpt-4": {"input": 0.03, "output": 0.06},
            "gpt-4-turbo": {"input": 0.01, "output": 0.03},
            "gpt-4-turbo-preview": {"input": 0.01, "output": 0.03},
            "gpt-3.5-turbo": {"input": 0.0015, "output": 0.002},
            "gpt-3.5-turbo-0125": {"input": 0.0005, "output": 0.0015},
        }

    async def interpret(self, cmd: str, context: Dict[str, Any]) -> CommandInterpretation:
        """Interpret command using OpenAI."""
        try:
            import time
            start_time = time.time()
            
            # Build enhanced context-aware prompt
            system_prompt = await self._build_enhanced_system_prompt(context)
            user_prompt = f"Interpret this command: {cmd}"
            
            # Call OpenAI API
            response_content = await self._call_openai_api(system_prompt, user_prompt)
            
            # Parse response into CommandInterpretation
            interpretation = self._parse_interpretation(response_content)
            
            response_time = (time.time() - start_time) * 1000
            logger.info(f"OpenAI interpretation completed in {response_time:.2f}ms")
            
            return interpretation
            
        except Exception as e:
            self.mark_error(e)
            raise LLMProviderError(self.provider.value, str(e), e)

    async def generate(self, prompt: str, **kwargs) -> LLMResponse:
        """Generate text using OpenAI."""
        try:
            import time
            start_time = time.time()
            
            max_tokens = kwargs.get('max_tokens', 1000)
            temperature = kwargs.get('temperature', 0.7)
            
            # Call OpenAI API
            content, tokens_used = await self._call_openai_generation(prompt, max_tokens, temperature)
            
            response_time = (time.time() - start_time) * 1000
            cost = self._calculate_cost(tokens_used)
            
            return LLMResponse(
                content=content,
                provider=self.provider.value,
                model=self.model,
                tokens_used=tokens_used,
                cost_estimate=cost,
                response_time_ms=response_time
            )
            
        except Exception as e:
            self.mark_error(e)
            raise LLMProviderError(self.provider.value, str(e), e)

    async def health_check(self) -> bool:
        """Check if OpenAI API is accessible."""
        try:
            # Simple API call to check health
            await self._call_openai_generation("test", 10, 0.1)
            self.reset_errors()
            return True
        except Exception as e:
            logger.warning(f"OpenAI health check failed: {e}")
            return False

    async def _call_openai_api(self, system_prompt: str, user_prompt: str) -> str:
        """Call OpenAI API for interpretation."""
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                max_tokens=500,
                temperature=0.3,
                response_format={"type": "json_object"}
            )
            
            return response.choices[0].message.content
            
        except Exception as e:
            logger.error(f"OpenAI API call failed: {e}")
            raise LLMProviderError(self.provider.value, f"API call failed: {str(e)}", e)

    async def _call_openai_generation(self, prompt: str, max_tokens: int, temperature: float) -> tuple[str, int]:
        """Call OpenAI API for text generation."""
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "user", "content": prompt}
                ],
                max_tokens=max_tokens,
                temperature=temperature
            )
            
            content = response.choices[0].message.content
            tokens_used = response.usage.total_tokens if response.usage else 0
            
            return content, tokens_used
            
        except Exception as e:
            logger.error(f"OpenAI generation API call failed: {e}")
            raise LLMProviderError(self.provider.value, f"Generation API call failed: {str(e)}", e)

    def _parse_interpretation(self, response_content: str) -> CommandInterpretation:
        """Parse API response into CommandInterpretation."""
        if not response_content:
            return CommandInterpretation(
                action="unknown",
                parameters={},
                confidence=0.0,
                reasoning="Empty response from API"
            )
            
        try:
            data = json.loads(response_content)
            
            # Validate required fields
            action = data.get("action", "unknown")
            parameters = data.get("parameters", {})
            confidence = data.get("confidence", 0.0)
            reasoning = data.get("reasoning", "No reasoning provided")
            
            # Ensure confidence is within valid range
            confidence = max(0.0, min(1.0, float(confidence)))
            
            return CommandInterpretation(
                action=action,
                parameters=parameters if isinstance(parameters, dict) else {},
                confidence=confidence,
                reasoning=reasoning
            )
        except (json.JSONDecodeError, ValueError, TypeError) as e:
            logger.warning(f"Failed to parse OpenAI response: {e}. Raw response: {response_content[:200]}...")
            return CommandInterpretation(
                action="unknown",
                parameters={},
                confidence=0.0,
                reasoning=f"Failed to parse response: {str(e)}"
            )

    def _calculate_cost(self, tokens_used: int) -> float:
        """Calculate estimated cost based on token usage."""
        if self.model not in self.token_costs:
            return 0.0
        
        # Assume 50/50 split between input and output tokens
        input_tokens = tokens_used // 2
        output_tokens = tokens_used - input_tokens
        
        costs = self.token_costs[self.model]
        input_cost = (input_tokens / 1000) * costs["input"]
        output_cost = (output_tokens / 1000) * costs["output"]
        
        return input_cost + output_cost


class AnthropicClient(LLMClient):
    """Anthropic API client."""

    def __init__(self, api_key: str, model: str = "claude-3-opus-20240229"):
        super().__init__(LLMProvider.ANTHROPIC, model)
        self.api_key = api_key
        self.base_url = "https://api.anthropic.com/v1"
        
        # Initialize Anthropic client
        try:
            import anthropic
            self.client = anthropic.AsyncAnthropic(api_key=api_key)
        except ImportError:
            raise LLMProviderError(self.provider.value, "Anthropic SDK not installed. Run: pip install anthropic")
        
        # Token costs per 1K tokens (approximate, updated for 2024)
        self.token_costs = {
            "claude-3-opus-20240229": {"input": 0.015, "output": 0.075},
            "claude-3-sonnet-20240229": {"input": 0.003, "output": 0.015},
            "claude-3-haiku-20240307": {"input": 0.00025, "output": 0.00125},
            "claude-3-5-sonnet-20241022": {"input": 0.003, "output": 0.015},
            "claude-3-5-haiku-20241022": {"input": 0.001, "output": 0.005},
        }

    async def interpret(self, cmd: str, context: Dict[str, Any]) -> CommandInterpretation:
        """Interpret command using Anthropic."""
        try:
            import time
            start_time = time.time()
            
            # Build enhanced context-aware prompt
            system_prompt = await self._build_enhanced_system_prompt(context)
            user_prompt = f"Interpret this command: {cmd}"
            
            # Call Anthropic API
            response_content = await self._call_anthropic_api(system_prompt, user_prompt)
            
            # Parse response into CommandInterpretation
            interpretation = self._parse_interpretation(response_content)
            
            response_time = (time.time() - start_time) * 1000
            logger.info(f"Anthropic interpretation completed in {response_time:.2f}ms")
            
            return interpretation
            
        except Exception as e:
            self.mark_error(e)
            raise LLMProviderError(self.provider.value, str(e), e)

    async def generate(self, prompt: str, **kwargs) -> LLMResponse:
        """Generate text using Anthropic."""
        try:
            import time
            start_time = time.time()
            
            max_tokens = kwargs.get('max_tokens', 1000)
            temperature = kwargs.get('temperature', 0.7)
            
            # Call Anthropic API
            content, tokens_used = await self._call_anthropic_generation(prompt, max_tokens, temperature)
            
            response_time = (time.time() - start_time) * 1000
            cost = self._calculate_cost(tokens_used)
            
            return LLMResponse(
                content=content,
                provider=self.provider.value,
                model=self.model,
                tokens_used=tokens_used,
                cost_estimate=cost,
                response_time_ms=response_time
            )
            
        except Exception as e:
            self.mark_error(e)
            raise LLMProviderError(self.provider.value, str(e), e)

    async def health_check(self) -> bool:
        """Check if Anthropic API is accessible."""
        try:
            # Simple API call to check health
            await self._call_anthropic_generation("test", 10, 0.1)
            self.reset_errors()
            return True
        except Exception as e:
            logger.warning(f"Anthropic health check failed: {e}")
            return False

    async def _call_anthropic_api(self, system_prompt: str, user_prompt: str) -> str:
        """Call Anthropic API for interpretation."""
        try:
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=500,
                temperature=0.3,
                system=system_prompt,
                messages=[
                    {"role": "user", "content": user_prompt}
                ]
            )
            
            return response.content[0].text
            
        except Exception as e:
            logger.error(f"Anthropic API call failed: {e}")
            raise LLMProviderError(self.provider.value, f"API call failed: {str(e)}", e)

    async def _call_anthropic_generation(self, prompt: str, max_tokens: int, temperature: float) -> tuple[str, int]:
        """Call Anthropic API for text generation."""
        try:
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                temperature=temperature,
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )
            
            content = response.content[0].text
            tokens_used = response.usage.input_tokens + response.usage.output_tokens
            
            return content, tokens_used
            
        except Exception as e:
            logger.error(f"Anthropic generation API call failed: {e}")
            raise LLMProviderError(self.provider.value, f"Generation API call failed: {str(e)}", e)

    def _parse_interpretation(self, response_content: str) -> CommandInterpretation:
        """Parse API response into CommandInterpretation."""
        if not response_content:
            return CommandInterpretation(
                action="unknown",
                parameters={},
                confidence=0.0,
                reasoning="Empty response from API"
            )
            
        try:
            data = json.loads(response_content)
            
            # Validate required fields
            action = data.get("action", "unknown")
            parameters = data.get("parameters", {})
            confidence = data.get("confidence", 0.0)
            reasoning = data.get("reasoning", "No reasoning provided")
            
            # Ensure confidence is within valid range
            confidence = max(0.0, min(1.0, float(confidence)))
            
            return CommandInterpretation(
                action=action,
                parameters=parameters if isinstance(parameters, dict) else {},
                confidence=confidence,
                reasoning=reasoning
            )
        except (json.JSONDecodeError, ValueError, TypeError) as e:
            logger.warning(f"Failed to parse Anthropic response: {e}. Raw response: {response_content[:200]}...")
            return CommandInterpretation(
                action="unknown",
                parameters={},
                confidence=0.0,
                reasoning=f"Failed to parse response: {str(e)}"
            )

    def _calculate_cost(self, tokens_used: int) -> float:
        """Calculate estimated cost based on token usage."""
        if self.model not in self.token_costs:
            return 0.0
        
        # Assume 50/50 split between input and output tokens
        input_tokens = tokens_used // 2
        output_tokens = tokens_used - input_tokens
        
        costs = self.token_costs[self.model]
        input_cost = (input_tokens / 1000) * costs["input"]
        output_cost = (output_tokens / 1000) * costs["output"]
        
        return input_cost + output_cost


class LocalModelClient(LLMClient):
    """Local model client (Ollama/LM Studio)."""

    def __init__(self, base_url: str, model: str, api_type: str = "ollama"):
        super().__init__(LLMProvider.LOCAL, model)
        self.base_url = base_url.rstrip('/')
        self.api_type = api_type  # "ollama" or "lmstudio"
        self.available_models = []

    async def list_available_models(self) -> List[str]:
        """List available models from the local server."""
        try:
            if self.api_type == "ollama":
                return await self._list_ollama_models()
            elif self.api_type == "lmstudio":
                return await self._list_lmstudio_models()
            else:
                logger.warning(f"Unknown API type: {self.api_type}")
                return []
        except Exception as e:
            logger.warning(f"Failed to list models from {self.api_type}: {e}")
            return []

    async def _list_ollama_models(self) -> List[str]:
        """List available Ollama models."""
        import httpx
        
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                response.raise_for_status()
                
                data = response.json()
                models = [model["name"] for model in data.get("models", [])]
                self.available_models = models
                return models
                
        except Exception as e:
            logger.warning(f"Failed to list Ollama models: {e}")
            return []

    async def _list_lmstudio_models(self) -> List[str]:
        """List available LM Studio models."""
        import httpx
        
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(f"{self.base_url}/v1/models")
                response.raise_for_status()
                
                data = response.json()
                models = [model["id"] for model in data.get("data", [])]
                self.available_models = models
                return models
                
        except Exception as e:
            logger.warning(f"Failed to list LM Studio models: {e}")
            return []

    async def select_best_model(self, task_complexity: str = "medium") -> str:
        """Select the best available model based on task complexity."""
        available = await self.list_available_models()
        
        if not available:
            logger.warning(f"No models available from {self.api_type}, using configured model: {self.model}")
            return self.model
        
        # Model preferences based on task complexity
        if task_complexity == "simple":
            preferred_models = [
                "llama3.2:1b", "llama3.2:3b", "phi3:mini", "gemma2:2b",
                "qwen2:1.5b", "tinyllama", "phi3", "gemma2:9b"
            ]
        elif task_complexity == "complex":
            preferred_models = [
                "llama3.1:70b", "llama3.1:405b", "qwen2:72b", "mixtral:8x22b",
                "llama3:70b", "codellama:70b", "mixtral:8x7b", "llama3.1:8b"
            ]
        else:  # medium
            preferred_models = [
                "llama3.1:8b", "llama3:8b", "mistral:7b", "codellama:7b",
                "qwen2:7b", "gemma2:9b", "phi3:14b", "llama3.2:3b"
            ]
        
        # Find the first preferred model that's available
        for preferred in preferred_models:
            for available_model in available:
                if preferred in available_model.lower():
                    logger.info(f"Selected model {available_model} for {task_complexity} task")
                    return available_model
        
        # If no preferred model found, use the first available
        selected = available[0]
        logger.info(f"Using first available model: {selected}")
        return selected

    def set_model(self, model: str) -> None:
        """Change the current model."""
        self.model = model
        logger.info(f"Changed {self.api_type} model to: {model}")

    async def interpret(self, cmd: str, context: Dict[str, Any]) -> CommandInterpretation:
        """Interpret command using local model."""
        try:
            import time
            start_time = time.time()
            
            # Build enhanced context-aware prompt
            system_prompt = await self._build_enhanced_system_prompt(context)
            user_prompt = f"Interpret this command: {cmd}"
            
            # Call local model API
            response_content = await self._call_local_api(system_prompt, user_prompt)
            
            # Parse response into CommandInterpretation
            interpretation = self._parse_interpretation(response_content)
            
            response_time = (time.time() - start_time) * 1000
            logger.info(f"Local model interpretation completed in {response_time:.2f}ms")
            
            return interpretation
            
        except Exception as e:
            self.mark_error(e)
            raise LLMProviderError(self.provider.value, str(e), e)

    async def generate(self, prompt: str, **kwargs) -> LLMResponse:
        """Generate text using local model."""
        try:
            import time
            start_time = time.time()
            
            max_tokens = kwargs.get('max_tokens', 1000)
            temperature = kwargs.get('temperature', 0.7)
            
            # Call local model API
            content, tokens_used = await self._call_local_generation(prompt, max_tokens, temperature)
            
            response_time = (time.time() - start_time) * 1000
            
            return LLMResponse(
                content=content,
                provider=self.provider.value,
                model=self.model,
                tokens_used=tokens_used,
                cost_estimate=0.0,  # Local models have no API cost
                response_time_ms=response_time
            )
            
        except Exception as e:
            self.mark_error(e)
            raise LLMProviderError(self.provider.value, str(e), e)

    async def health_check(self) -> bool:
        """Check if local model is accessible."""
        try:
            # Simple API call to check health
            await self._call_local_generation("test", 10, 0.1)
            self.reset_errors()
            return True
        except Exception:
            return False

    async def _call_local_api(self, system_prompt: str, user_prompt: str) -> str:
        """Call local model API for interpretation."""
        if self.api_type == "ollama":
            return await self._call_ollama_api(system_prompt, user_prompt)
        elif self.api_type == "lmstudio":
            return await self._call_lmstudio_api(system_prompt, user_prompt)
        else:
            raise ValueError(f"Unsupported local API type: {self.api_type}")

    async def _call_local_generation(self, prompt: str, max_tokens: int, temperature: float) -> tuple[str, int]:
        """Call local model API for text generation."""
        if self.api_type == "ollama":
            return await self._call_ollama_generation(prompt, max_tokens, temperature)
        elif self.api_type == "lmstudio":
            return await self._call_lmstudio_generation(prompt, max_tokens, temperature)
        else:
            raise ValueError(f"Unsupported local API type: {self.api_type}")

    async def _call_ollama_api(self, system_prompt: str, user_prompt: str) -> str:
        """Call Ollama API."""
        import httpx
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "stream": False,
            "options": {
                "temperature": 0.3,
                "num_predict": 500
            }
        }
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/chat",
                    json=payload,
                    headers={"Content-Type": "application/json"}
                )
                response.raise_for_status()
                
                data = response.json()
                return data["message"]["content"]
                
        except httpx.RequestError as e:
            raise LLMProviderError(self.provider.value, f"Ollama connection failed: {str(e)}", e)
        except httpx.HTTPStatusError as e:
            raise LLMProviderError(self.provider.value, f"Ollama HTTP error {e.response.status_code}: {e.response.text}", e)
        except KeyError as e:
            raise LLMProviderError(self.provider.value, f"Unexpected Ollama response format: missing {str(e)}", e)

    async def _call_ollama_generation(self, prompt: str, max_tokens: int, temperature: float) -> tuple[str, int]:
        """Call Ollama API for generation."""
        import httpx
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens
            }
        }
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/chat",
                    json=payload,
                    headers={"Content-Type": "application/json"}
                )
                response.raise_for_status()
                
                data = response.json()
                content = data["message"]["content"]
                
                # Ollama doesn't provide token counts in the same way, estimate based on content
                estimated_tokens = len(content.split()) * 1.3  # Rough estimation
                
                return content, int(estimated_tokens)
                
        except httpx.RequestError as e:
            raise LLMProviderError(self.provider.value, f"Ollama connection failed: {str(e)}", e)
        except httpx.HTTPStatusError as e:
            raise LLMProviderError(self.provider.value, f"Ollama HTTP error {e.response.status_code}: {e.response.text}", e)
        except KeyError as e:
            raise LLMProviderError(self.provider.value, f"Unexpected Ollama response format: missing {str(e)}", e)

    async def _call_lmstudio_api(self, system_prompt: str, user_prompt: str) -> str:
        """Call LM Studio API."""
        import httpx
        
        # LM Studio uses OpenAI-compatible API format
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.3,
            "max_tokens": 500,
            "stream": False
        }
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.base_url}/v1/chat/completions",
                    json=payload,
                    headers={"Content-Type": "application/json"}
                )
                response.raise_for_status()
                
                data = response.json()
                return data["choices"][0]["message"]["content"]
                
        except httpx.RequestError as e:
            raise LLMProviderError(self.provider.value, f"LM Studio connection failed: {str(e)}", e)
        except httpx.HTTPStatusError as e:
            raise LLMProviderError(self.provider.value, f"LM Studio HTTP error {e.response.status_code}: {e.response.text}", e)
        except (KeyError, IndexError) as e:
            raise LLMProviderError(self.provider.value, f"Unexpected LM Studio response format: {str(e)}", e)

    async def _call_lmstudio_generation(self, prompt: str, max_tokens: int, temperature: float) -> tuple[str, int]:
        """Call LM Studio API for generation."""
        import httpx
        
        # LM Studio uses OpenAI-compatible API format
        payload = {
            "model": self.model,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False
        }
        
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.base_url}/v1/chat/completions",
                    json=payload,
                    headers={"Content-Type": "application/json"}
                )
                response.raise_for_status()
                
                data = response.json()
                content = data["choices"][0]["message"]["content"]
                tokens_used = data.get("usage", {}).get("total_tokens", 0)
                
                # If no token count provided, estimate
                if tokens_used == 0:
                    tokens_used = int(len(content.split()) * 1.3)
                
                return content, tokens_used
                
        except httpx.RequestError as e:
            raise LLMProviderError(self.provider.value, f"LM Studio connection failed: {str(e)}", e)
        except httpx.HTTPStatusError as e:
            raise LLMProviderError(self.provider.value, f"LM Studio HTTP error {e.response.status_code}: {e.response.text}", e)
        except (KeyError, IndexError) as e:
            raise LLMProviderError(self.provider.value, f"Unexpected LM Studio response format: {str(e)}", e)

    def _parse_interpretation(self, response_content: str) -> CommandInterpretation:
        """Parse API response into CommandInterpretation."""
        try:
            data = json.loads(response_content)
            return CommandInterpretation(
                action=data.get("action", "unknown"),
                parameters=data.get("parameters", {}),
                confidence=data.get("confidence", 0.0),
                reasoning=data.get("reasoning", "No reasoning provided")
            )
        except json.JSONDecodeError:
            return CommandInterpretation(
                action="unknown",
                parameters={},
                confidence=0.0,
                reasoning="Failed to parse response"
            )


class OllamaCloudClient(LLMClient):
    """Ollama Cloud API client for free cloud-hosted models."""

    def __init__(self, api_key: Optional[str] = None, model: str = "llama3.1"):
        super().__init__(LLMProvider.OLLAMA_CLOUD, model)
        self.api_key = api_key  # Optional for free tier
        self.base_url = "https://api.ollama.ai/v1"
        
        # Available free models
        self.free_models = [
            "llama3.1", "llama3.1:8b", "llama3.1:70b",
            "llama2", "llama2:7b", "llama2:13b",
            "mistral", "mistral:7b",
            "codellama", "codellama:7b"
        ]

    async def interpret(self, cmd: str, context: Dict[str, Any]) -> CommandInterpretation:
        """Interpret command using Ollama Cloud."""
        try:
            import time
            start_time = time.time()
            
            # Build enhanced context-aware prompt
            system_prompt = await self._build_enhanced_system_prompt(context)
            user_prompt = f"Interpret this command: {cmd}"
            
            response_content = await self._call_ollama_cloud_api(system_prompt, user_prompt)
            interpretation = self._parse_interpretation(response_content)
            
            response_time = (time.time() - start_time) * 1000
            logger.info(f"Ollama Cloud interpretation completed in {response_time:.2f}ms")
            
            return interpretation
            
        except Exception as e:
            self.mark_error(e)
            raise LLMProviderError(self.provider.value, str(e), e)

    async def generate(self, prompt: str, **kwargs) -> LLMResponse:
        """Generate text using Ollama Cloud."""
        try:
            import time
            start_time = time.time()
            
            max_tokens = kwargs.get('max_tokens', 1000)
            temperature = kwargs.get('temperature', 0.7)
            
            content, tokens_used = await self._call_ollama_cloud_generation(prompt, max_tokens, temperature)
            
            response_time = (time.time() - start_time) * 1000
            
            return LLMResponse(
                content=content,
                provider=self.provider.value,
                model=self.model,
                tokens_used=tokens_used,
                cost_estimate=0.0,  # Free tier
                response_time_ms=response_time
            )
            
        except Exception as e:
            self.mark_error(e)
            raise LLMProviderError(self.provider.value, str(e), e)

    async def health_check(self) -> bool:
        """Check if Ollama Cloud is accessible."""
        try:
            await self._call_ollama_cloud_generation("test", 10, 0.1)
            self.reset_errors()
            return True
        except Exception as e:
            logger.warning(f"Ollama Cloud health check failed: {e}")
            return False

    async def _call_ollama_cloud_api(self, system_prompt: str, user_prompt: str) -> str:
        """Call Ollama Cloud API for interpretation."""
        import httpx
        
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "max_tokens": 500,
            "temperature": 0.3,
            "stream": False
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=30.0
            )
            response.raise_for_status()
            
            data = response.json()
            return data["choices"][0]["message"]["content"]

    async def _call_ollama_cloud_generation(self, prompt: str, max_tokens: int, temperature: float) -> tuple[str, int]:
        """Call Ollama Cloud API for text generation."""
        import httpx
        
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=30.0
            )
            response.raise_for_status()
            
            data = response.json()
            content = data["choices"][0]["message"]["content"]
            tokens_used = data.get("usage", {}).get("total_tokens", 0)
            
            return content, tokens_used

    def _parse_interpretation(self, response_content: str) -> CommandInterpretation:
        """Parse API response into CommandInterpretation."""
        if not response_content:
            return CommandInterpretation(
                action="unknown",
                parameters={},
                confidence=0.0,
                reasoning="Empty response from API"
            )
            
        try:
            data = json.loads(response_content)
            
            action = data.get("action", "unknown")
            parameters = data.get("parameters", {})
            confidence = data.get("confidence", 0.0)
            reasoning = data.get("reasoning", "No reasoning provided")
            
            confidence = max(0.0, min(1.0, float(confidence)))
            
            return CommandInterpretation(
                action=action,
                parameters=parameters if isinstance(parameters, dict) else {},
                confidence=confidence,
                reasoning=reasoning
            )
        except (json.JSONDecodeError, ValueError, TypeError) as e:
            logger.warning(f"Failed to parse Ollama Cloud response: {e}. Raw response: {response_content[:200]}...")
            return CommandInterpretation(
                action="unknown",
                parameters={},
                confidence=0.0,
                reasoning=f"Failed to parse response: {str(e)}"
            )


class OpenRouterClient(LLMClient):
    """OpenRouter API client for free tier models."""

    def __init__(self, api_key: Optional[str] = None, model: str = "meta-llama/llama-3.1-8b-instruct:free"):
        super().__init__(LLMProvider.OPENROUTER, model)
        self.api_key = api_key
        self.base_url = "https://openrouter.ai/api/v1"
        
        # Available free models
        self.free_models = [
            "meta-llama/llama-3.1-8b-instruct:free",
            "microsoft/phi-3-mini-128k-instruct:free",
            "google/gemma-2-9b-it:free",
            "mistralai/mistral-7b-instruct:free",
            "huggingfaceh4/zephyr-7b-beta:free"
        ]

    async def interpret(self, cmd: str, context: Dict[str, Any]) -> CommandInterpretation:
        """Interpret command using OpenRouter."""
        try:
            import time
            start_time = time.time()
            
            # Build enhanced context-aware prompt
            system_prompt = await self._build_enhanced_system_prompt(context)
            user_prompt = f"Interpret this command: {cmd}"
            
            response_content = await self._call_openrouter_api(system_prompt, user_prompt)
            interpretation = self._parse_interpretation(response_content)
            
            response_time = (time.time() - start_time) * 1000
            logger.info(f"OpenRouter interpretation completed in {response_time:.2f}ms")
            
            return interpretation
            
        except Exception as e:
            self.mark_error(e)
            raise LLMProviderError(self.provider.value, str(e), e)

    async def generate(self, prompt: str, **kwargs) -> LLMResponse:
        """Generate text using OpenRouter."""
        try:
            import time
            start_time = time.time()
            
            max_tokens = kwargs.get('max_tokens', 1000)
            temperature = kwargs.get('temperature', 0.7)
            
            content, tokens_used = await self._call_openrouter_generation(prompt, max_tokens, temperature)
            
            response_time = (time.time() - start_time) * 1000
            
            return LLMResponse(
                content=content,
                provider=self.provider.value,
                model=self.model,
                tokens_used=tokens_used,
                cost_estimate=0.0,  # Free tier
                response_time_ms=response_time
            )
            
        except Exception as e:
            self.mark_error(e)
            raise LLMProviderError(self.provider.value, str(e), e)

    async def health_check(self) -> bool:
        """Check if OpenRouter is accessible."""
        try:
            await self._call_openrouter_generation("test", 10, 0.1)
            self.reset_errors()
            return True
        except Exception as e:
            logger.warning(f"OpenRouter health check failed: {e}")
            return False

    async def _call_openrouter_api(self, system_prompt: str, user_prompt: str) -> str:
        """Call OpenRouter API for interpretation."""
        import httpx
        
        headers = {
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/nexus-assistant",
            "X-Title": "Nexus Personal Assistant"
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "max_tokens": 500,
            "temperature": 0.3
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=30.0
            )
            response.raise_for_status()
            
            data = response.json()
            return data["choices"][0]["message"]["content"]

    async def _call_openrouter_generation(self, prompt: str, max_tokens: int, temperature: float) -> tuple[str, int]:
        """Call OpenRouter API for text generation."""
        import httpx
        
        headers = {
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/nexus-assistant",
            "X-Title": "Nexus Personal Assistant"
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": temperature
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=30.0
            )
            response.raise_for_status()
            
            data = response.json()
            content = data["choices"][0]["message"]["content"]
            tokens_used = data.get("usage", {}).get("total_tokens", 0)
            
            return content, tokens_used

    def _parse_interpretation(self, response_content: str) -> CommandInterpretation:
        """Parse API response into CommandInterpretation."""
        if not response_content:
            return CommandInterpretation(
                action="unknown",
                parameters={},
                confidence=0.0,
                reasoning="Empty response from API"
            )
            
        try:
            data = json.loads(response_content)
            
            action = data.get("action", "unknown")
            parameters = data.get("parameters", {})
            confidence = data.get("confidence", 0.0)
            reasoning = data.get("reasoning", "No reasoning provided")
            
            confidence = max(0.0, min(1.0, float(confidence)))
            
            return CommandInterpretation(
                action=action,
                parameters=parameters if isinstance(parameters, dict) else {},
                confidence=confidence,
                reasoning=reasoning
            )
        except (json.JSONDecodeError, ValueError, TypeError) as e:
            logger.warning(f"Failed to parse OpenRouter response: {e}. Raw response: {response_content[:200]}...")
            return CommandInterpretation(
                action="unknown",
                parameters={},
                confidence=0.0,
                reasoning=f"Failed to parse response: {str(e)}"
            )


class GroqClient(LLMClient):
    """Groq API client for fast free inference."""

    def __init__(self, api_key: str, model: str = "llama-3.1-8b-instant"):
        super().__init__(LLMProvider.GROQ, model)
        self.api_key = api_key
        self.base_url = "https://api.groq.com/openai/v1"
        
        # Available free models (fast inference)
        self.free_models = [
            "llama-3.1-8b-instant",
            "llama-3.1-70b-versatile",
            "llama3-8b-8192",
            "llama3-70b-8192",
            "mixtral-8x7b-32768",
            "gemma-7b-it"
        ]

    async def interpret(self, cmd: str, context: Dict[str, Any]) -> CommandInterpretation:
        """Interpret command using Groq."""
        try:
            import time
            start_time = time.time()
            
            # Build enhanced context-aware prompt
            system_prompt = await self._build_enhanced_system_prompt(context)
            user_prompt = f"Interpret this command: {cmd}"
            
            response_content = await self._call_groq_api(system_prompt, user_prompt)
            interpretation = self._parse_interpretation(response_content)
            
            response_time = (time.time() - start_time) * 1000
            logger.info(f"Groq interpretation completed in {response_time:.2f}ms")
            
            return interpretation
            
        except Exception as e:
            self.mark_error(e)
            raise LLMProviderError(self.provider.value, str(e), e)

    async def generate(self, prompt: str, **kwargs) -> LLMResponse:
        """Generate text using Groq."""
        try:
            import time
            start_time = time.time()
            
            max_tokens = kwargs.get('max_tokens', 1000)
            temperature = kwargs.get('temperature', 0.7)
            
            content, tokens_used = await self._call_groq_generation(prompt, max_tokens, temperature)
            
            response_time = (time.time() - start_time) * 1000
            
            return LLMResponse(
                content=content,
                provider=self.provider.value,
                model=self.model,
                tokens_used=tokens_used,
                cost_estimate=0.0,  # Free tier
                response_time_ms=response_time
            )
            
        except Exception as e:
            self.mark_error(e)
            raise LLMProviderError(self.provider.value, str(e), e)

    async def health_check(self) -> bool:
        """Check if Groq is accessible."""
        try:
            await self._call_groq_generation("test", 10, 0.1)
            self.reset_errors()
            return True
        except Exception as e:
            logger.warning(f"Groq health check failed: {e}")
            return False

    async def _call_groq_api(self, system_prompt: str, user_prompt: str) -> str:
        """Call Groq API for interpretation."""
        import httpx
        
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }
        
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "max_tokens": 500,
            "temperature": 0.3
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=30.0
            )
            response.raise_for_status()
            
            data = response.json()
            return data["choices"][0]["message"]["content"]

    async def _call_groq_generation(self, prompt: str, max_tokens: int, temperature: float) -> tuple[str, int]:
        """Call Groq API for text generation."""
        import httpx
        
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }
        
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": temperature
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=30.0
            )
            response.raise_for_status()
            
            data = response.json()
            content = data["choices"][0]["message"]["content"]
            tokens_used = data.get("usage", {}).get("total_tokens", 0)
            
            return content, tokens_used

    def _parse_interpretation(self, response_content: str) -> CommandInterpretation:
        """Parse API response into CommandInterpretation."""
        if not response_content:
            return CommandInterpretation(
                action="unknown",
                parameters={},
                confidence=0.0,
                reasoning="Empty response from API"
            )
            
        try:
            data = json.loads(response_content)
            
            action = data.get("action", "unknown")
            parameters = data.get("parameters", {})
            confidence = data.get("confidence", 0.0)
            reasoning = data.get("reasoning", "No reasoning provided")
            
            confidence = max(0.0, min(1.0, float(confidence)))
            
            return CommandInterpretation(
                action=action,
                parameters=parameters if isinstance(parameters, dict) else {},
                confidence=confidence,
                reasoning=reasoning
            )
        except (json.JSONDecodeError, ValueError, TypeError) as e:
            logger.warning(f"Failed to parse Groq response: {e}. Raw response: {response_content[:200]}...")
            return CommandInterpretation(
                action="unknown",
                parameters={},
                confidence=0.0,
                reasoning=f"Failed to parse response: {str(e)}"
            )


class LLMManager:
    """Manages multiple LLM providers with fallback and advanced caching."""

    def __init__(self, cache_ttl_seconds: int = 3600, cache_max_size: int = 1000):
        self.providers: List[LLMClient] = []
        self.usage_stats: Dict[str, UsageStats] = {}
        
        # Enhanced caching system
        self.response_cache: Dict[str, CacheEntry] = {}
        self.cache_ttl_seconds = cache_ttl_seconds
        self.cache_max_size = cache_max_size
        self.cache_stats = CacheStats()
        
        # Background task for cache cleanup (will be started when needed)
        self._cleanup_task: Optional[asyncio.Task] = None
        
        # Context injection support
        self.context_injector: Optional[ContextInjector] = None

    def _start_cache_cleanup(self) -> None:
        """Start background task for cache cleanup."""
        try:
            # Only start if we have a running event loop
            loop = asyncio.get_running_loop()
            if self._cleanup_task is None or self._cleanup_task.done():
                self._cleanup_task = loop.create_task(self._cache_cleanup_loop())
        except RuntimeError:
            # No running event loop, cleanup will be started later when needed
            pass

    async def _cache_cleanup_loop(self) -> None:
        """Background loop to clean up expired cache entries."""
        while True:
            try:
                await asyncio.sleep(300)  # Clean up every 5 minutes
                self._cleanup_expired_entries()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in cache cleanup loop: {e}")

    def _cleanup_expired_entries(self) -> None:
        """Remove expired cache entries."""
        current_time = time.time()
        expired_keys = [
            key for key, entry in self.response_cache.items()
            if entry.is_expired()
        ]
        
        for key in expired_keys:
            del self.response_cache[key]
        
        if expired_keys:
            logger.debug(f"Cleaned up {len(expired_keys)} expired cache entries")

    def add_provider(self, provider: LLMClient) -> None:
        """Add an LLM provider."""
        self.providers.append(provider)
        
        # Initialize detailed usage stats
        provider_key = f"{provider.provider.value}_{provider.model}"
        self.usage_stats[provider_key] = UsageStats(
            provider_name=provider.provider.value,
            model=provider.model
        )
        
        # Set context injector if available
        if self.context_injector:
            provider.set_context_injector(self.context_injector)
        
        logger.info(f"Added LLM provider: {provider.provider.value} ({provider.model})")

    def set_context_injector(self, context_injector: ContextInjector) -> None:
        """Set context injector for all providers."""
        self.context_injector = context_injector
        
        # Apply to existing providers
        for provider in self.providers:
            provider.set_context_injector(context_injector)
        
        logger.info("Context injector set for LLM manager and all providers")

    def remove_provider(self, provider: LLMClient) -> None:
        """Remove an LLM provider."""
        if provider in self.providers:
            self.providers.remove(provider)
            logger.info(f"Removed LLM provider: {provider.provider.value}")

    async def interpret(self, cmd: str, context: Dict[str, Any]) -> CommandInterpretation:
        """Interpret command with fallback and caching."""
        # Start cleanup task if not already running
        self._start_cache_cleanup()
        
        # Update request stats
        self.cache_stats.total_requests += 1
        
        # Check cache first
        cache_key = self._get_cache_key(cmd, context)
        cached_entry = self.response_cache.get(cache_key)
        
        if cached_entry and not cached_entry.is_expired():
            # Cache hit
            self.cache_stats.cache_hits += 1
            self.cache_stats.total_tokens_saved += cached_entry.tokens_saved
            self.cache_stats.total_cost_saved += cached_entry.cost_saved
            
            logger.debug(f"Cache hit for command: {cmd[:50]}... (saved {cached_entry.tokens_saved} tokens, ${cached_entry.cost_saved:.4f})")
            return cached_entry.interpretation
        
        # Cache miss - remove expired entry if exists
        if cached_entry and cached_entry.is_expired():
            del self.response_cache[cache_key]
        
        self.cache_stats.cache_misses += 1

        # Try each provider in order
        last_error = None
        for provider in self.providers:
            if not provider.is_available:
                logger.debug(f"Skipping unavailable provider: {provider.provider.value}")
                continue

            try:
                logger.debug(f"Trying provider: {provider.provider.value}")
                
                # Get provider stats key
                provider_key = f"{provider.provider.value}_{provider.model}"
                stats = self.usage_stats[provider_key]
                
                # Record start time
                start_time = time.time()
                
                # Get interpretation
                interpretation = await provider.interpret(cmd, context)
                
                # Calculate response time
                response_time_ms = (time.time() - start_time) * 1000
                
                # Estimate tokens and cost for tracking
                estimated_input_tokens = self._estimate_input_tokens(cmd, context)
                estimated_output_tokens = self._estimate_output_tokens(interpretation)
                estimated_cost = self._estimate_cost(provider, estimated_input_tokens + estimated_output_tokens)
                
                # Update success stats
                stats.update_request_stats(
                    success=True,
                    response_time_ms=response_time_ms,
                    input_tokens=estimated_input_tokens,
                    output_tokens=estimated_output_tokens,
                    cost=estimated_cost
                )
                
                # Cache the result
                self._cache_interpretation(cache_key, interpretation, provider, 
                                         estimated_input_tokens + estimated_output_tokens, estimated_cost)
                
                logger.info(f"Successfully interpreted command using {provider.provider.value} "
                           f"(tokens: {estimated_input_tokens + estimated_output_tokens}, "
                           f"cost: ${estimated_cost:.4f}, time: {response_time_ms:.2f}ms)")
                return interpretation
                
            except LLMProviderError as e:
                last_error = e
                # Update failure stats
                provider_key = f"{provider.provider.value}_{provider.model}"
                stats = self.usage_stats[provider_key]
                response_time_ms = (time.time() - start_time) * 1000 if 'start_time' in locals() else 0.0
                stats.update_request_stats(success=False, response_time_ms=response_time_ms)
                
                logger.warning(f"Provider {provider.provider.value} failed: {e}")
                continue
            except Exception as e:
                last_error = e
                # Update failure stats
                provider_key = f"{provider.provider.value}_{provider.model}"
                stats = self.usage_stats[provider_key]
                response_time_ms = (time.time() - start_time) * 1000 if 'start_time' in locals() else 0.0
                stats.update_request_stats(success=False, response_time_ms=response_time_ms)
                
                logger.error(f"Unexpected error with provider {provider.provider.value}: {e}")
                continue

        # All providers failed
        if last_error:
            raise LLMError(f"All LLM providers failed. Last error: {last_error}")
        else:
            raise LLMError("No available LLM providers")

    async def interpret_with_complexity(self, cmd: str, context: Dict[str, Any], complexity: str = "medium") -> CommandInterpretation:
        """Interpret command with complexity-based model selection."""
        # Start cleanup task if not already running
        self._start_cache_cleanup()
        
        # Update request stats
        self.cache_stats.total_requests += 1
        
        # Check cache first (complexity affects cache key)
        cache_key = self._get_cache_key(cmd, context, complexity)
        cached_entry = self.response_cache.get(cache_key)
        
        if cached_entry and not cached_entry.is_expired():
            # Cache hit
            self.cache_stats.cache_hits += 1
            self.cache_stats.total_tokens_saved += cached_entry.tokens_saved
            self.cache_stats.total_cost_saved += cached_entry.cost_saved
            
            logger.debug(f"Cache hit for complex command: {cmd[:50]}... (saved {cached_entry.tokens_saved} tokens, ${cached_entry.cost_saved:.4f})")
            return cached_entry.interpretation
        
        # Cache miss
        if cached_entry and cached_entry.is_expired():
            del self.response_cache[cache_key]
        
        self.cache_stats.cache_misses += 1

        # Try to use local models with appropriate complexity selection
        local_providers = [p for p in self.providers if p.provider == LLMProvider.LOCAL and p.is_available]
        
        for provider in local_providers:
            try:
                # Select best model for the task complexity
                if hasattr(provider, 'select_best_model'):
                    best_model = await provider.select_best_model(complexity)
                    provider.set_model(best_model)
                
                logger.debug(f"Trying local provider: {provider.provider.value} with model {provider.model}")
                
                # Get provider stats key
                provider_key = f"{provider.provider.value}_{provider.model}"
                stats = self.usage_stats.get(provider_key)
                if not stats:
                    # Create stats if model changed
                    stats = UsageStats(provider_name=provider.provider.value, model=provider.model)
                    self.usage_stats[provider_key] = stats
                
                # Record start time
                start_time = time.time()
                
                # Get interpretation
                interpretation = await provider.interpret(cmd, context)
                
                # Calculate response time
                response_time_ms = (time.time() - start_time) * 1000
                
                # Estimate tokens and cost for tracking
                estimated_input_tokens = self._estimate_input_tokens(cmd, context)
                estimated_output_tokens = self._estimate_output_tokens(interpretation)
                estimated_cost = self._estimate_cost(provider, estimated_input_tokens + estimated_output_tokens)
                
                # Update success stats
                stats.update_request_stats(
                    success=True,
                    response_time_ms=response_time_ms,
                    input_tokens=estimated_input_tokens,
                    output_tokens=estimated_output_tokens,
                    cost=estimated_cost
                )
                
                # Cache the result
                self._cache_interpretation(cache_key, interpretation, provider, 
                                         estimated_input_tokens + estimated_output_tokens, estimated_cost)
                
                logger.info(f"Successfully interpreted command using {provider.provider.value} ({provider.model}) "
                           f"(tokens: {estimated_input_tokens + estimated_output_tokens}, "
                           f"cost: ${estimated_cost:.4f}, time: {response_time_ms:.2f}ms)")
                return interpretation
                
            except Exception as e:
                # Update failure stats
                provider_key = f"{provider.provider.value}_{provider.model}"
                stats = self.usage_stats.get(provider_key)
                if stats:
                    response_time_ms = (time.time() - start_time) * 1000 if 'start_time' in locals() else 0.0
                    stats.update_request_stats(success=False, response_time_ms=response_time_ms)
                
                logger.warning(f"Local provider {provider.provider.value} failed: {e}")
                continue
        
        # Fallback to regular interpretation with cloud providers
        return await self.interpret(cmd, context)

    async def list_all_available_models(self) -> Dict[str, List[str]]:
        """List available models from all providers."""
        results = {}
        
        for provider in self.providers:
            provider_name = provider.provider.value
            
            if hasattr(provider, 'list_available_models'):
                try:
                    models = await provider.list_available_models()
                    results[provider_name] = models
                except Exception as e:
                    logger.warning(f"Failed to list models from {provider_name}: {e}")
                    results[provider_name] = []
            else:
                # For providers without model listing, just show the configured model
                results[provider_name] = [provider.model]
        
        return results

    def get_model_recommendations(self, task_type: str = "general") -> Dict[str, str]:
        """Get model recommendations for different task types."""
        recommendations = {
            "simple_commands": {
                "local": "llama3.2:3b or phi3:mini",
                "cloud_free": "groq/llama-3.1-8b-instant",
                "cloud_paid": "gpt-3.5-turbo"
            },
            "complex_reasoning": {
                "local": "llama3.1:8b or mistral:7b", 
                "cloud_free": "openrouter/meta-llama/llama-3.1-8b-instruct:free",
                "cloud_paid": "gpt-4 or claude-3-opus"
            },
            "code_generation": {
                "local": "codellama:7b or qwen2-coder:7b",
                "cloud_free": "groq/llama-3.1-8b-instant",
                "cloud_paid": "gpt-4 or claude-3.5-sonnet"
            },
            "creative_writing": {
                "local": "llama3.1:8b or mistral:7b",
                "cloud_free": "openrouter/meta-llama/llama-3.1-8b-instruct:free", 
                "cloud_paid": "claude-3-opus or gpt-4"
            }
        }
        
        return recommendations.get(task_type, recommendations["simple_commands"])

    async def generate(self, prompt: str, provider_preference: Optional[str] = None, **kwargs) -> LLMResponse:
        """Generate text with optional provider preference."""
        # Try preferred provider first if specified
        if provider_preference:
            preferred_provider = self._get_provider_by_name(provider_preference)
            if preferred_provider and preferred_provider.is_available:
                try:
                    start_time = time.time()
                    response = await preferred_provider.generate(prompt, **kwargs)
                    response_time_ms = (time.time() - start_time) * 1000
                    
                    # Update usage stats
                    self._update_generation_stats(preferred_provider, response, response_time_ms)
                    return response
                except Exception as e:
                    # Update failure stats
                    provider_key = f"{preferred_provider.provider.value}_{preferred_provider.model}"
                    stats = self.usage_stats.get(provider_key)
                    if stats:
                        response_time_ms = (time.time() - start_time) * 1000 if 'start_time' in locals() else 0.0
                        stats.update_request_stats(success=False, response_time_ms=response_time_ms)
                    
                    logger.warning(f"Preferred provider {provider_preference} failed: {e}")

        # Try all available providers
        last_error = None
        for provider in self.providers:
            if not provider.is_available:
                continue

            try:
                start_time = time.time()
                response = await provider.generate(prompt, **kwargs)
                response_time_ms = (time.time() - start_time) * 1000
                
                # Update usage stats
                self._update_generation_stats(provider, response, response_time_ms)
                return response
            except Exception as e:
                last_error = e
                # Update failure stats
                provider_key = f"{provider.provider.value}_{provider.model}"
                stats = self.usage_stats.get(provider_key)
                if stats:
                    response_time_ms = (time.time() - start_time) * 1000 if 'start_time' in locals() else 0.0
                    stats.update_request_stats(success=False, response_time_ms=response_time_ms)
                
                logger.warning(f"Provider {provider.provider.value} failed: {e}")
                continue

        # All providers failed
        if last_error:
            raise LLMError(f"All LLM providers failed. Last error: {last_error}")
        else:
            raise LLMError("No available LLM providers")

    async def health_check_all(self) -> Dict[str, bool]:
        """Check health of all providers."""
        results = {}
        for provider in self.providers:
            try:
                is_healthy = await provider.health_check()
                results[provider.provider.value] = is_healthy
                if is_healthy and not provider.is_available:
                    provider.reset_errors()
                    logger.info(f"Provider {provider.provider.value} is back online")
            except Exception as e:
                results[provider.provider.value] = False
                logger.error(f"Health check failed for {provider.provider.value}: {e}")
        
        return results

    def get_usage_stats(self) -> Dict[str, Dict[str, Any]]:
        """Get usage statistics."""
        return {key: stats.to_dict() for key, stats in self.usage_stats.items()}
    
    def get_provider_usage_summary(self) -> Dict[str, Dict[str, Any]]:
        """Get aggregated usage summary by provider."""
        provider_summary = {}
        
        for provider_key, stats in self.usage_stats.items():
            provider_name = stats.provider_name
            
            if provider_name not in provider_summary:
                provider_summary[provider_name] = {
                    "total_requests": 0,
                    "successful_requests": 0,
                    "failed_requests": 0,
                    "total_tokens": 0,
                    "total_cost": 0.0,
                    "models_used": [],
                    "avg_response_time_ms": 0.0,
                    "success_rate": 0.0
                }
            
            summary = provider_summary[provider_name]
            summary["total_requests"] += stats.total_requests
            summary["successful_requests"] += stats.successful_requests
            summary["failed_requests"] += stats.failed_requests
            summary["total_tokens"] += stats.total_tokens
            summary["total_cost"] += stats.total_cost
            summary["models_used"].append(stats.model)
        
        # Calculate aggregated metrics
        for provider_name, summary in provider_summary.items():
            if summary["total_requests"] > 0:
                summary["success_rate"] = summary["successful_requests"] / summary["total_requests"]
            
            # Calculate weighted average response time
            total_response_time = 0.0
            total_successful = 0
            for provider_key, stats in self.usage_stats.items():
                if stats.provider_name == provider_name:
                    total_response_time += stats.total_response_time_ms
                    total_successful += stats.successful_requests
            
            if total_successful > 0:
                summary["avg_response_time_ms"] = total_response_time / total_successful
            
            # Remove duplicates from models_used
            summary["models_used"] = list(set(summary["models_used"]))
        
        return provider_summary
    
    def get_cost_breakdown(self) -> Dict[str, Any]:
        """Get detailed cost breakdown."""
        total_cost = sum(stats.total_cost for stats in self.usage_stats.values())
        total_tokens = sum(stats.total_tokens for stats in self.usage_stats.values())
        
        cost_breakdown = {
            "total_cost": total_cost,
            "total_tokens": total_tokens,
            "avg_cost_per_token": total_cost / total_tokens if total_tokens > 0 else 0.0,
            "by_provider": {},
            "by_model": {},
            "cache_savings": {
                "tokens_saved": self.cache_stats.total_tokens_saved,
                "cost_saved": self.cache_stats.total_cost_saved,
                "percentage_saved": (self.cache_stats.total_cost_saved / (total_cost + self.cache_stats.total_cost_saved)) * 100 
                                  if (total_cost + self.cache_stats.total_cost_saved) > 0 else 0.0
            }
        }
        
        # Cost by provider
        for provider_key, stats in self.usage_stats.items():
            provider_name = stats.provider_name
            if provider_name not in cost_breakdown["by_provider"]:
                cost_breakdown["by_provider"][provider_name] = {
                    "cost": 0.0,
                    "tokens": 0,
                    "percentage": 0.0
                }
            
            cost_breakdown["by_provider"][provider_name]["cost"] += stats.total_cost
            cost_breakdown["by_provider"][provider_name]["tokens"] += stats.total_tokens
        
        # Calculate percentages for providers
        for provider_data in cost_breakdown["by_provider"].values():
            if total_cost > 0:
                provider_data["percentage"] = (provider_data["cost"] / total_cost) * 100
        
        # Cost by model
        for provider_key, stats in self.usage_stats.items():
            model_key = f"{stats.provider_name}_{stats.model}"
            cost_breakdown["by_model"][model_key] = {
                "cost": stats.total_cost,
                "tokens": stats.total_tokens,
                "percentage": (stats.total_cost / total_cost) * 100 if total_cost > 0 else 0.0
            }
        
        return cost_breakdown
    
    def get_performance_metrics(self) -> Dict[str, Any]:
        """Get performance metrics across all providers."""
        if not self.usage_stats:
            return {}
        
        all_response_times = []
        all_tokens_per_second = []
        total_requests = 0
        total_successful = 0
        min_response_times = []
        max_response_times = []
        
        for stats in self.usage_stats.values():
            if stats.successful_requests > 0:
                all_response_times.append(stats.avg_response_time_ms)
                all_tokens_per_second.append(stats.tokens_per_second)
                if stats.min_response_time_ms != float('inf'):
                    min_response_times.append(stats.min_response_time_ms)
                max_response_times.append(stats.max_response_time_ms)
            total_requests += stats.total_requests
            total_successful += stats.successful_requests
        
        return {
            "overall_success_rate": total_successful / total_requests if total_requests > 0 else 0.0,
            "avg_response_time_ms": sum(all_response_times) / len(all_response_times) if all_response_times else 0.0,
            "min_response_time_ms": min(min_response_times) if min_response_times else 0.0,
            "max_response_time_ms": max(max_response_times) if max_response_times else 0.0,
            "avg_tokens_per_second": sum(all_tokens_per_second) / len(all_tokens_per_second) if all_tokens_per_second else 0.0,
            "total_providers": len(self.providers),
            "active_providers": len([p for p in self.providers if p.is_available]),
            "cache_hit_rate": self.cache_stats.hit_rate,
            "total_requests": total_requests,
            "total_successful_requests": total_successful
        }
    
    def reset_usage_stats(self) -> None:
        """Reset all usage statistics."""
        for stats in self.usage_stats.values():
            stats.total_requests = 0
            stats.successful_requests = 0
            stats.failed_requests = 0
            stats.total_input_tokens = 0
            stats.total_output_tokens = 0
            stats.total_tokens = 0
            stats.total_cost = 0.0
            stats.total_response_time_ms = 0.0
            stats.min_response_time_ms = float('inf')
            stats.max_response_time_ms = 0.0
            stats.session_start_time = 0.0
            stats.last_request_time = 0.0
        
        # Reset cache stats but preserve structure
        self.cache_stats = CacheStats()
        logger.info("Usage statistics reset")
    
    def export_usage_stats(self, filepath: str) -> None:
        """Export usage statistics to a JSON file."""
        import json
        from pathlib import Path
        
        export_data = {
            "timestamp": time.time(),
            "usage_stats": self.get_usage_stats(),
            "provider_summary": self.get_provider_usage_summary(),
            "cost_breakdown": self.get_cost_breakdown(),
            "performance_metrics": self.get_performance_metrics(),
            "cache_stats": self.get_cache_stats()
        }
        
        try:
            Path(filepath).parent.mkdir(parents=True, exist_ok=True)
            with open(filepath, 'w') as f:
                json.dump(export_data, f, indent=2, default=str)
            logger.info(f"Usage statistics exported to {filepath}")
        except Exception as e:
            logger.error(f"Failed to export usage statistics: {e}")
    
    def import_usage_stats(self, filepath: str) -> None:
        """Import usage statistics from a JSON file."""
        import json
        
        try:
            with open(filepath, 'r') as f:
                import_data = json.load(f)
            
            # Restore usage stats
            if "usage_stats" in import_data:
                for provider_key, stats_dict in import_data["usage_stats"].items():
                    if provider_key in self.usage_stats:
                        stats = self.usage_stats[provider_key]
                        # Only update non-calculated fields
                        updatable_fields = [
                            'total_requests', 'successful_requests', 'failed_requests',
                            'total_input_tokens', 'total_output_tokens', 'total_tokens',
                            'total_cost', 'estimated_cost', 'total_response_time_ms',
                            'min_response_time_ms', 'max_response_time_ms',
                            'session_start_time', 'last_request_time'
                        ]
                        
                        for key, value in stats_dict.items():
                            if key in updatable_fields and hasattr(stats, key):
                                setattr(stats, key, value)
            
            logger.info(f"Usage statistics imported from {filepath}")
        except Exception as e:
            logger.error(f"Failed to import usage statistics: {e}")
    
    def get_daily_usage_report(self) -> str:
        """Generate a human-readable daily usage report."""
        cost_breakdown = self.get_cost_breakdown()
        performance_metrics = self.get_performance_metrics()
        provider_summary = self.get_provider_usage_summary()
        
        report = []
        report.append("=== Daily LLM Usage Report ===")
        report.append(f"Generated at: {time.strftime('%Y-%m-%d %H:%M:%S')}")
        report.append("")
        
        # Overall metrics
        report.append("📊 Overall Metrics:")
        report.append(f"  • Total Requests: {performance_metrics.get('total_requests', 0)}")
        report.append(f"  • Success Rate: {performance_metrics.get('overall_success_rate', 0):.1%}")
        report.append(f"  • Avg Response Time: {performance_metrics.get('avg_response_time_ms', 0):.1f}ms")
        report.append(f"  • Cache Hit Rate: {performance_metrics.get('cache_hit_rate', 0):.1%}")
        report.append("")
        
        # Cost breakdown
        report.append("💰 Cost Breakdown:")
        report.append(f"  • Total Cost: ${cost_breakdown.get('total_cost', 0):.4f}")
        report.append(f"  • Total Tokens: {cost_breakdown.get('total_tokens', 0):,}")
        report.append(f"  • Avg Cost/Token: ${cost_breakdown.get('avg_cost_per_token', 0):.6f}")
        
        cache_savings = cost_breakdown.get('cache_savings', {})
        report.append(f"  • Cache Savings: ${cache_savings.get('cost_saved', 0):.4f} ({cache_savings.get('percentage_saved', 0):.1f}%)")
        report.append("")
        
        # Provider breakdown
        report.append("🤖 Provider Usage:")
        for provider_name, summary in provider_summary.items():
            report.append(f"  • {provider_name}:")
            report.append(f"    - Requests: {summary['total_requests']} (success: {summary['success_rate']:.1%})")
            report.append(f"    - Tokens: {summary['total_tokens']:,}")
            report.append(f"    - Cost: ${summary['total_cost']:.4f}")
            report.append(f"    - Avg Response: {summary['avg_response_time_ms']:.1f}ms")
            report.append(f"    - Models: {', '.join(summary['models_used'])}")
        
        return "\n".join(report)

    def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache performance statistics."""
        return {
            "total_requests": self.cache_stats.total_requests,
            "cache_hits": self.cache_stats.cache_hits,
            "cache_misses": self.cache_stats.cache_misses,
            "hit_rate": self.cache_stats.hit_rate,
            "miss_rate": self.cache_stats.miss_rate,
            "total_tokens_saved": self.cache_stats.total_tokens_saved,
            "total_cost_saved": self.cache_stats.total_cost_saved,
            "cache_size": len(self.response_cache),
            "cache_max_size": self.cache_max_size,
            "cache_ttl_seconds": self.cache_ttl_seconds
        }

    def clear_cache(self) -> None:
        """Clear the response cache."""
        self.response_cache.clear()
        # Reset cache stats but keep request counts
        old_total = self.cache_stats.total_requests
        old_hits = self.cache_stats.cache_hits
        old_misses = self.cache_stats.cache_misses
        
        self.cache_stats = CacheStats()
        self.cache_stats.total_requests = old_total
        self.cache_stats.cache_hits = old_hits
        self.cache_stats.cache_misses = old_misses
        
        logger.info("LLM response cache cleared")

    def set_cache_ttl(self, ttl_seconds: int) -> None:
        """Set cache TTL for new entries."""
        self.cache_ttl_seconds = ttl_seconds
        logger.info(f"Cache TTL set to {ttl_seconds} seconds")

    def set_cache_max_size(self, max_size: int) -> None:
        """Set maximum cache size."""
        self.cache_max_size = max_size
        # Trim cache if needed
        if len(self.response_cache) > max_size:
            self._trim_cache()
        logger.info(f"Cache max size set to {max_size}")

    def _get_provider_by_name(self, name: str) -> Optional[LLMClient]:
        """Get provider by name."""
        for provider in self.providers:
            if provider.provider.value == name:
                return provider
        return None

    def _get_cache_key(self, cmd: str, context: Dict[str, Any], complexity: Optional[str] = None) -> str:
        """Generate cache key for command and context."""
        # Create a simplified context for caching
        cache_context = {
            "active_window": context.get("active_window", ""),
            "process": context.get("process", ""),
            "working_dir": context.get("working_dir", "")
        }
        
        # Include complexity in cache key if provided
        cache_data = {
            "command": cmd,
            "context": cache_context,
            "complexity": complexity
        }
        
        cache_string = json.dumps(cache_data, sort_keys=True)
        return hashlib.md5(cache_string.encode()).hexdigest()

    def _cache_interpretation(self, cache_key: str, interpretation: CommandInterpretation, 
                            provider: LLMClient, tokens_saved: int, cost_saved: float) -> None:
        """Cache an interpretation result with TTL and metadata."""
        cache_entry = CacheEntry(
            interpretation=interpretation,
            timestamp=time.time(),
            ttl_seconds=self.cache_ttl_seconds,
            provider=provider.provider.value,
            model=provider.model,
            tokens_saved=tokens_saved,
            cost_saved=cost_saved
        )
        
        self.response_cache[cache_key] = cache_entry
        
        # Implement LRU cache behavior if at max size
        if len(self.response_cache) > self.cache_max_size:
            self._trim_cache()
        
        logger.debug(f"Cached interpretation for {tokens_saved} tokens, ${cost_saved:.4f} cost")

    def _trim_cache(self) -> None:
        """Remove oldest cache entries to maintain max size."""
        if len(self.response_cache) <= self.cache_max_size:
            return
        
        # Sort by timestamp and remove oldest entries
        sorted_entries = sorted(
            self.response_cache.items(),
            key=lambda x: x[1].timestamp
        )
        
        entries_to_remove = len(self.response_cache) - self.cache_max_size
        for i in range(entries_to_remove):
            key_to_remove = sorted_entries[i][0]
            del self.response_cache[key_to_remove]
        
        logger.debug(f"Trimmed {entries_to_remove} cache entries to maintain max size")

    def _estimate_input_tokens(self, cmd: str, context: Dict[str, Any]) -> int:
        """Estimate input token count."""
        # Combine command and context for estimation
        context_str = json.dumps(context, default=str)
        text_content = f"{cmd} {context_str}"
        # Rough estimation: 1 token per 4 characters
        return len(text_content) // 4
    
    def _estimate_output_tokens(self, interpretation: CommandInterpretation) -> int:
        """Estimate output token count."""
        output_content = f"{interpretation.action} {json.dumps(interpretation.parameters)} {interpretation.reasoning}"
        # Rough estimation: 1 token per 4 characters
        return len(output_content) // 4
    
    def _estimate_tokens(self, cmd: str, context: Dict[str, Any], interpretation: CommandInterpretation) -> int:
        """Estimate total token count for backward compatibility."""
        return self._estimate_input_tokens(cmd, context) + self._estimate_output_tokens(interpretation)

    def _estimate_cost(self, provider: LLMClient, tokens: int) -> float:
        """Estimate cost for caching statistics."""
        # For local models, cost is 0
        if provider.provider == LLMProvider.LOCAL:
            return 0.0
        
        # For cloud providers, use rough estimates
        cost_per_1k_tokens = {
            LLMProvider.OPENAI: 0.002,  # GPT-3.5-turbo average
            LLMProvider.ANTHROPIC: 0.008,  # Claude average
            LLMProvider.GROQ: 0.0,  # Free tier
            LLMProvider.OLLAMA_CLOUD: 0.0,  # Free tier
            LLMProvider.OPENROUTER: 0.0,  # Free tier
        }
        
        rate = cost_per_1k_tokens.get(provider.provider, 0.001)
        return (tokens / 1000) * rate

    def _update_generation_stats(self, provider: LLMClient, response: LLMResponse, response_time_ms: float) -> None:
        """Update generation statistics."""
        provider_key = f"{provider.provider.value}_{provider.model}"
        stats = self.usage_stats.get(provider_key)
        
        if not stats:
            # Create stats if not exists (e.g., model changed)
            stats = UsageStats(provider_name=provider.provider.value, model=provider.model)
            self.usage_stats[provider_key] = stats
        
        # Estimate input/output token split (rough approximation)
        input_tokens = response.tokens_used // 3  # Assume 1/3 input
        output_tokens = response.tokens_used - input_tokens  # 2/3 output
        
        stats.update_request_stats(
            success=True,
            response_time_ms=response_time_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost=response.cost_estimate
        )

    def __del__(self):
        """Cleanup background tasks."""
        if self._cleanup_task and not self._cleanup_task.done():
            self._cleanup_task.cancel()


def create_llm_client(provider_config: Dict[str, Any]) -> LLMClient:
    """Factory function to create LLM clients from configuration."""
    provider_type = provider_config.get("type", "").lower()
    
    if provider_type == "openai":
        return OpenAIClient(
            api_key=provider_config["api_key"],
            model=provider_config.get("model", "gpt-4")
        )
    elif provider_type == "anthropic":
        return AnthropicClient(
            api_key=provider_config["api_key"],
            model=provider_config.get("model", "claude-3-opus-20240229")
        )
    elif provider_type == "local":
        return LocalModelClient(
            base_url=provider_config["base_url"],
            model=provider_config["model"],
            api_type=provider_config.get("api_type", "ollama")
        )
    elif provider_type == "ollama_cloud":
        return OllamaCloudClient(
            api_key=provider_config.get("api_key"),  # Optional for free tier
            model=provider_config.get("model", "llama3.1")
        )
    elif provider_type == "openrouter":
        return OpenRouterClient(
            api_key=provider_config.get("api_key"),  # Optional for free tier
            model=provider_config.get("model", "meta-llama/llama-3.1-8b-instruct:free")
        )
    elif provider_type == "groq":
        return GroqClient(
            api_key=provider_config["api_key"],  # Required for Groq
            model=provider_config.get("model", "llama-3.1-8b-instant")
        )
    else:
        raise ValueError(f"Unsupported LLM provider type: {provider_type}")


def create_llm_manager_from_config(config: Dict[str, Any]) -> LLMManager:
    """Create LLM manager from configuration."""
    # Get cache configuration
    cache_config = config.get("llm_cache", {})
    cache_ttl_seconds = cache_config.get("ttl_seconds", 3600)  # Default 1 hour
    cache_max_size = cache_config.get("max_size", 1000)  # Default 1000 entries
    
    manager = LLMManager(cache_ttl_seconds=cache_ttl_seconds, cache_max_size=cache_max_size)
    
    providers_config = config.get("llm_providers", [])
    for provider_config in providers_config:
        try:
            client = create_llm_client(provider_config)
            manager.add_provider(client)
        except Exception as e:
            logger.error(f"Failed to create LLM provider {provider_config.get('type', 'unknown')}: {e}")
    
    return manager


# Example configuration with free providers prioritized:
"""
# LLM Cache Configuration
llm_cache:
  ttl_seconds: 3600      # Cache entries expire after 1 hour
  max_size: 1000         # Maximum number of cached entries

llm_providers:
  # Free providers (recommended for daily use)
  - type: "groq"
    api_key: "gsk_..."  # Free Groq API key
    model: "llama-3.1-8b-instant"
  - type: "openrouter"
    api_key: "sk-or-..."  # Optional for free tier
    model: "meta-llama/llama-3.1-8b-instruct:free"
  - type: "ollama_cloud"
    # api_key: optional for free tier
    model: "llama3.1"
  
  # Local models (completely free)
  - type: "local"
    base_url: "http://localhost:11434"
    model: "llama3.1"
    api_type: "ollama"
  
  # Paid providers (fallback for complex tasks)
  - type: "openai"
    api_key: "sk-..."
    model: "gpt-3.5-turbo"  # Cheaper option
  - type: "anthropic"
    api_key: "sk-ant-..."
    model: "claude-3-haiku-20240307"  # Cheaper option
"""