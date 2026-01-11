"""
OpenRouter Model Adapter for InternAgent

Implements the BaseModel interface for OpenRouter models.
OpenRouter provides unified access to multiple LLM providers through a single API.
"""

import json
import logging
import os
from typing import Dict, List, Optional, Any, Union
from json_repair import repair_json

import httpx

from .base_model import BaseModel

logger = logging.getLogger(__name__)


class OpenRouterModel(BaseModel):
    """OpenRouter implementation of the BaseModel interface."""
    
    def __init__(self, 
                api_key: Optional[str] = None, 
                model_name: str = "openai/gpt-4o", 
                max_tokens: int = 4096,
                temperature: float = 0.7,
                timeout: int = 120,
                site_url: Optional[str] = None,
                site_name: Optional[str] = None,
                base_url: Optional[str] = None,
                max_retries: int = 3):
        """
        Initialize the OpenRouter model adapter.
        
        Args:
            api_key: OpenRouter API key (defaults to OPENROUTER_API_KEY environment variable)
            model_name: Model identifier to use (e.g., "openai/gpt-4o", "anthropic/claude-3-opus")
            max_tokens: Maximum tokens to generate by default
            temperature: Default temperature setting (0 to 1)
            timeout: Timeout in seconds for API calls
            site_url: Optional site URL for OpenRouter rankings
            site_name: Optional site name for OpenRouter rankings
            base_url: Optional custom base URL (defaults to OpenRouter API)
            max_retries: Maximum number of retry attempts for failed requests
        """
        super().__init__()
        
        self.api_key = api_key or os.environ.get("OPENROUTER_API_KEY")
        
        # Use provided base_url, or default to official OpenRouter API
        if base_url:
            self.base_url = base_url
        else:
            # Try proxy first, fallback to official API
            proxy_url = os.environ.get("OPENROUTER_PROXY_URL")
            self.base_url = proxy_url or "http://172.25.74.142:3001/proxy/openrouter/v1/chat/completions"
        
        if not self.api_key:
            logger.warning("OpenRouter API key not provided. Please set OPENROUTER_API_KEY environment variable.")
            
        self.model_name = model_name
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout
        self.max_retries = max_retries
        self.site_url = site_url or os.environ.get("OPENROUTER_SITE_URL", "")
        self.site_name = site_name or os.environ.get("OPENROUTER_SITE_NAME", "InternAgent")
        
        # Build headers
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        if self.site_url:
            self.headers["HTTP-Referer"] = self.site_url
        if self.site_name:
            self.headers["X-Title"] = self.site_name
            
        logger.info(f"OpenRouter client initialized with model: {self.model_name}, base_url: {self.base_url}")
    
    async def _make_request(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Make HTTP request to OpenRouter API with retry logic.
        
        Args:
            payload: Request payload
            
        Returns:
            Response JSON
            
        Raises:
            Exception: If all retry attempts fail
        """
        last_error = None
        
        for attempt in range(self.max_retries):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    logger.debug(f"Attempt {attempt + 1}/{self.max_retries} - Sending request to {self.base_url}")
                    response = await client.post(
                        self.base_url,
                        headers=self.headers,
                        json=payload
                    )
                    response.raise_for_status()
                    return response.json()
                    
            except httpx.TimeoutException as e:
                last_error = e
                logger.warning(f"Request timeout on attempt {attempt + 1}/{self.max_retries}: {e}")
                if attempt < self.max_retries - 1:
                    await self._exponential_backoff(attempt)
                    
            except httpx.HTTPStatusError as e:
                last_error = e
                error_text = e.response.text
                logger.error(f"HTTP error on attempt {attempt + 1}/{self.max_retries}: {e.response.status_code} - {error_text}")
                
                # Don't retry on client errors (4xx) except 429 (rate limit)
                if 400 <= e.response.status_code < 500 and e.response.status_code != 429:
                    raise
                    
                if attempt < self.max_retries - 1:
                    await self._exponential_backoff(attempt)
                    
            except Exception as e:
                last_error = e
                logger.error(f"Unexpected error on attempt {attempt + 1}/{self.max_retries}: {e}")
                if attempt < self.max_retries - 1:
                    await self._exponential_backoff(attempt)
        
        # All retries failed
        raise Exception(f"All {self.max_retries} retry attempts failed. Last error: {last_error}")
    
    async def _exponential_backoff(self, attempt: int):
        """Wait with exponential backoff before retry."""
        import asyncio
        wait_time = min(2 ** attempt, 10)  # Cap at 10 seconds
        logger.info(f"Waiting {wait_time}s before retry...")
        await asyncio.sleep(wait_time)
    
    async def generate(self, 
                      prompt: str, 
                      system_prompt: Optional[str] = None,
                      temperature: Optional[float] = None,
                      max_tokens: Optional[int] = None,
                      stop_sequences: Optional[List[str]] = None,
                      **kwargs) -> str:
        """
        Generate text based on the provided prompt using OpenRouter API.
        
        Args:
            prompt: The user prompt to send to the model
            system_prompt: Optional system prompt to guide the model
            temperature: Controls randomness (0 to 1)
            max_tokens: Maximum number of tokens to generate
            stop_sequences: List of sequences at which to stop generation
            **kwargs: Additional model-specific parameters
            
        Returns:
            Generated text response from the model
        """
        # Build messages in standard OpenAI format
        messages = []
        if system_prompt:
            messages.append({
                "role": "system",
                "content": system_prompt
            })
        messages.append({
            "role": "user",
            "content": prompt
        })
        
        temperature = temperature if temperature is not None else self.temperature
        max_tokens = max_tokens if max_tokens is not None else self.max_tokens
        
        # Build request payload
        payload = {
            "model": self.model_name,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            **kwargs
        }
        
        if stop_sequences:
            payload["stop"] = stop_sequences
        
        try:
            result = await self._make_request(payload)
            
            # Extract text from standard OpenAI response format
            return result["choices"][0]["message"]["content"]
            
        except Exception as e:
            logger.error(f"Error generating response from OpenRouter: {e}")
            raise
    
    async def generate_with_json_output(self, 
                                       prompt: str, 
                                       json_schema: Dict[str, Any],
                                       system_prompt: Optional[str] = None,
                                       temperature: Optional[float] = None,
                                       **kwargs) -> Dict[str, Any]:
        """
        Generate a response formatted as JSON according to the provided schema.
        
        Uses tool calling to ensure structured JSON output.
        
        Args:
            prompt: The user prompt to send to the model
            json_schema: JSON schema defining the expected response structure
            system_prompt: Optional system prompt to guide the model
            temperature: Controls randomness (0 to 1)
            **kwargs: Additional model-specific parameters
            
        Returns:
            JSON response matching the provided schema
        """
        # Build messages in standard OpenAI format
        messages = []
        if system_prompt:
            messages.append({
                "role": "system",
                "content": system_prompt
            })
        messages.append({
            "role": "user",
            "content": prompt
        })
        
        temperature = temperature if temperature is not None else self.temperature
        
        # Define a tool for structured output using the provided schema
        tool = {
            "type": "function",
            "function": {
                "name": "return_json",
                "description": "Return structured JSON data according to the specified schema",
                "parameters": json_schema
            }
        }
        
        # Build request payload
        payload = {
            "model": self.model_name,
            "messages": messages,
            "max_tokens": self.max_tokens,
            "temperature": temperature,
            "tools": [tool],
            "tool_choice": {"type": "function", "function": {"name": "return_json"}},
            **kwargs
        }
        
        try:
            result = await self._make_request(payload)
            
            # Extract function call arguments from standard OpenAI response format
            choice = result["choices"][0]
            message = choice["message"]
            
            if message.get("tool_calls"):
                tool_call = message["tool_calls"][0]
                arguments_str = tool_call["function"]["arguments"]
                try:
                    result_dict = json.loads(arguments_str)
                    return result_dict
                except json.JSONDecodeError:
                    logger.error(f"Model returned invalid JSON in function call: {arguments_str}")
                    # Try to repair the JSON
                    result_text_repair = repair_json(arguments_str)
                    if result_text_repair:
                        try:
                            result_dict = json.loads(result_text_repair)
                            return result_dict
                        except json.JSONDecodeError:
                            logger.error(f"Repaired JSON still invalid: {result_text_repair}")
                            raise ValueError("Model did not return valid JSON after repair")
                    else:
                        raise ValueError("Model did not return valid JSON")
            
            # Fallback: try to extract from message content
            logger.warning("No tool calls found, trying to extract JSON from message content")
            text_content = message.get("content", "")
            try:
                result_dict = json.loads(text_content)
                return result_dict
            except json.JSONDecodeError:
                result_text_repair = repair_json(text_content)
                if result_text_repair:
                    try:
                        result_dict = json.loads(result_text_repair)
                        return result_dict
                    except json.JSONDecodeError:
                        raise ValueError("Failed to parse JSON from text content")
                raise ValueError("No valid JSON found in response")
                    
        except json.JSONDecodeError as e:
            logger.error(f"Failed to decode JSON response: {e}")
            raise ValueError(f"Model did not return valid JSON: {e}")
        except Exception as e:
            logger.error(f"Error generating JSON response from OpenRouter: {e}")
            raise
    
    async def generate_json(self, 
                          prompt: str, 
                          schema: Dict[str, Any],
                          system_prompt: Optional[str] = None,
                          temperature: Optional[float] = None,
                          default: Optional[Dict[str, Any]] = None,
                          **kwargs) -> Dict[str, Any]:
        """
        Generate JSON output from the model.
        
        Args:
            prompt: User prompt to generate from
            schema: JSON schema that the output should conform to
            system_prompt: System prompt (instructions for the model)
            temperature: Sampling temperature (0.0 to 1.0)
            default: Default JSON to return if generation fails
            **kwargs: Additional model-specific parameters
            
        Returns:
            JSON output as a Python dictionary
            
        Raises:
            ModelError: If generation fails and no default is provided
        """
        try:
            return await self.generate_with_json_output(
                prompt=prompt,
                json_schema=schema,
                system_prompt=system_prompt,
                temperature=temperature,
                **kwargs
            )
        except Exception as e:
            logger.error(f"Error in generate_json: {e}")
            if default is not None:
                logger.warning(f"Returning default JSON due to error: {e}")
                return default
            raise

    async def embed(self, text: Union[str, List[str]]) -> Union[List[float], List[List[float]]]:
        """
        Generate embeddings for the given text(s).
        
        Note: OpenRouter doesn't have a native embedding endpoint. 
        This method will raise NotImplementedError. For embeddings, 
        consider using OpenAI's API directly or another provider.
        
        Args:
            text: Text string or list of strings to embed
            
        Returns:
            Embedding vector or list of embedding vectors
            
        Raises:
            NotImplementedError: OpenRouter doesn't support embeddings
        """
        logger.error("OpenRouter does not support embeddings. Use OpenAI or another provider for embedding generation.")
        raise NotImplementedError(
            "OpenRouter does not provide an embedding endpoint. "
            "Please use OpenAI's API directly or another embedding provider."
        )
    
    @classmethod
    def from_config(cls, config: Dict[str, Any]) -> 'OpenRouterModel':
        """
        Create an OpenRouter model instance from a configuration dictionary.

        This factory method enables consistent model instantiation across the system
        based on configuration settings.
        
        Args:
            config: Configuration dictionary with model settings
            
        Returns:
            Configured OpenRouterModel instance
        """
        return cls(
            api_key=config.get("api_key"),
            model_name=config.get("model_name", "openai/gpt-4o"),
            max_tokens=config.get("max_tokens", 4096),
            temperature=config.get("temperature", 0.7),
            timeout=config.get("timeout", 120),
            site_url=config.get("site_url"),
            site_name=config.get("site_name"),
            base_url=config.get("base_url"),
            max_retries=config.get("max_retries", 3)
        )