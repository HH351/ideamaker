"""
Gemini Model Adapter for InternAgent

Implements the BaseModel interface for Google Gemini models.
Uses the official Google GenAI SDK for accessing Gemini models.
"""

import json
import logging
import os
from typing import Dict, List, Optional, Any, Union
from json_repair import repair_json

from google import genai
from google.genai import types

from .base_model import BaseModel

logger = logging.getLogger(__name__)


class GeminiModel(BaseModel):
    """Gemini implementation of the BaseModel interface."""
    
    def __init__(self, 
                api_key: Optional[str] = None, 
                model_name: str = "gemini-2.0-flash-exp", 
                max_tokens: int = 4096,
                temperature: float = 0.7,
                timeout: int = 120,
                max_retries: int = 3,
                top_p: Optional[float] = None,
                top_k: Optional[int] = None):
        """
        Initialize the Gemini model adapter.
        
        Args:
            api_key: Google API key (defaults to GOOGLE_API_KEY environment variable)
            model_name: Model identifier to use (e.g., "gemini-2.0-flash-exp", "gemini-1.5-pro")
            max_tokens: Maximum tokens to generate by default
            temperature: Default temperature setting (0 to 2)
            timeout: Timeout in seconds for API calls
            max_retries: Maximum number of retry attempts for failed requests
            top_p: Optional nucleus sampling parameter
            top_k: Optional top-k sampling parameter
        """
        super().__init__()
        
        self.api_key = api_key or os.environ.get("GOOGLE_API_KEY")
        
        if not self.api_key:
            logger.warning("Google API key not provided. Please set GOOGLE_API_KEY environment variable.")
            
        self.model_name = model_name
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout
        self.max_retries = max_retries
        self.top_p = top_p
        self.top_k = top_k
        
        # Initialize Gemini client
        try:
            self.client = genai.Client(api_key=self.api_key)
            logger.info(f"Gemini client initialized with model: {self.model_name}")
        except Exception as e:
            logger.error(f"Failed to initialize Gemini client: {e}")
            raise
    
    def _build_generation_config(self, 
                                 temperature: Optional[float] = None,
                                 max_tokens: Optional[int] = None,
                                 stop_sequences: Optional[List[str]] = None,
                                 **kwargs) -> types.GenerateContentConfig:
        """
        Build generation configuration for Gemini API.
        
        Args:
            temperature: Controls randomness (0 to 2)
            max_tokens: Maximum number of tokens to generate
            stop_sequences: List of sequences at which to stop generation
            **kwargs: Additional model-specific parameters
            
        Returns:
            GenerateContentConfig object
        """
        config_dict = {
            "temperature": temperature if temperature is not None else self.temperature,
            "max_output_tokens": max_tokens if max_tokens is not None else self.max_tokens,
        }
        
        if stop_sequences:
            config_dict["stop_sequences"] = stop_sequences
            
        if self.top_p is not None:
            config_dict["top_p"] = self.top_p
            
        if self.top_k is not None:
            config_dict["top_k"] = self.top_k
        
        # Merge additional kwargs
        config_dict.update(kwargs)
        
        return types.GenerateContentConfig(**config_dict)
    
    async def _make_request_with_retry(self, 
                                       model: str,
                                       contents: Union[str, List[Dict[str, Any]]],
                                       config: types.GenerateContentConfig) -> Any:
        """
        Make request to Gemini API with retry logic.
        
        Args:
            model: Model name
            contents: Prompt contents
            config: Generation configuration
            
        Returns:
            Response from Gemini API
            
        Raises:
            Exception: If all retry attempts fail
        """
        last_error = None
        
        for attempt in range(self.max_retries):
            try:
                logger.debug(f"Attempt {attempt + 1}/{self.max_retries} - Sending request to Gemini API")
                
                response = self.client.models.generate_content(
                    model=model,
                    contents=contents,
                    config=config
                )
                
                return response
                
            except Exception as e:
                last_error = e
                logger.warning(f"Request failed on attempt {attempt + 1}/{self.max_retries}: {e}")
                
                if attempt < self.max_retries - 1:
                    import asyncio
                    wait_time = min(2 ** attempt, 10)  # Exponential backoff, cap at 10 seconds
                    logger.info(f"Waiting {wait_time}s before retry...")
                    await asyncio.sleep(wait_time)
        
        # All retries failed
        raise Exception(f"All {self.max_retries} retry attempts failed. Last error: {last_error}")
    
    async def generate(self, 
                      prompt: str, 
                      system_prompt: Optional[str] = None,
                      temperature: Optional[float] = None,
                      max_tokens: Optional[int] = None,
                      stop_sequences: Optional[List[str]] = None,
                      **kwargs) -> str:
        """
        Generate text based on the provided prompt using Gemini API.
        
        Args:
            prompt: The user prompt to send to the model
            system_prompt: Optional system prompt to guide the model
            temperature: Controls randomness (0 to 2)
            max_tokens: Maximum number of tokens to generate
            stop_sequences: List of sequences at which to stop generation
            **kwargs: Additional model-specific parameters
            
        Returns:
            Generated text response from the model
        """
        # Build generation config
        config = self._build_generation_config(
            temperature=temperature,
            max_tokens=max_tokens,
            stop_sequences=stop_sequences,
            **kwargs
        )
        
        # Add system instruction if provided
        if system_prompt:
            config.system_instruction = system_prompt
        
        try:
            response = await self._make_request_with_retry(
                model=self.model_name,
                contents=prompt,
                config=config
            )
            
            # Extract text from response
            return response.text
            
        except Exception as e:
            logger.error(f"Error generating response from Gemini: {e}")
            raise
    
    async def generate_with_json_output(self, 
                                       prompt: str, 
                                       json_schema: Dict[str, Any],
                                       system_prompt: Optional[str] = None,
                                       temperature: Optional[float] = None,
                                       **kwargs) -> Dict[str, Any]:
        """
        Generate a response formatted as JSON according to the provided schema.
        
        Uses Gemini's JSON mode to ensure structured output.
        
        Args:
            prompt: The user prompt to send to the model
            json_schema: JSON schema defining the expected response structure
            system_prompt: Optional system prompt to guide the model
            temperature: Controls randomness (0 to 2)
            **kwargs: Additional model-specific parameters
            
        Returns:
            JSON response matching the provided schema
        """
        # Build generation config with JSON schema
        config = self._build_generation_config(
            temperature=temperature,
            **kwargs
        )
        
        # Set response MIME type to JSON
        config.response_mime_type = "application/json"
        
        # Set response schema if supported
        if json_schema:
            config.response_schema = json_schema
        
        # Add system instruction if provided
        if system_prompt:
            config.system_instruction = system_prompt
        
        # Enhance prompt to request JSON output
        enhanced_prompt = f"{prompt}\n\nPlease respond with valid JSON that matches the provided schema."
        
        try:
            response = await self._make_request_with_retry(
                model=self.model_name,
                contents=enhanced_prompt,
                config=config
            )
            
            # Extract and parse JSON from response
            text_content = response.text
            
            try:
                result_dict = json.loads(text_content)
                return result_dict
            except json.JSONDecodeError:
                logger.warning(f"Failed to decode JSON, attempting repair: {text_content}")
                # Try to repair the JSON
                result_text_repair = repair_json(text_content)
                if result_text_repair:
                    try:
                        result_dict = json.loads(result_text_repair)
                        return result_dict
                    except json.JSONDecodeError:
                        logger.error(f"Repaired JSON still invalid: {result_text_repair}")
                        raise ValueError("Model did not return valid JSON after repair")
                else:
                    raise ValueError("Model did not return valid JSON")
                    
        except json.JSONDecodeError as e:
            logger.error(f"Failed to decode JSON response: {e}")
            raise ValueError(f"Model did not return valid JSON: {e}")
        except Exception as e:
            logger.error(f"Error generating JSON response from Gemini: {e}")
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
            temperature: Sampling temperature (0.0 to 2.0)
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
        Generate embeddings for the given text(s) using Gemini embedding models.
        
        Args:
            text: Text string or list of strings to embed
            
        Returns:
            Embedding vector or list of embedding vectors
        """
        try:
            # Use Gemini embedding model
            embedding_model = "models/text-embedding-004"
            
            if isinstance(text, str):
                # Single text embedding
                result = self.client.models.embed_content(
                    model=embedding_model,
                    content=text
                )
                return result.embedding
            else:
                # Batch embedding
                embeddings = []
                for single_text in text:
                    result = self.client.models.embed_content(
                        model=embedding_model,
                        content=single_text
                    )
                    embeddings.append(result.embedding)
                return embeddings
                
        except Exception as e:
            logger.error(f"Error generating embeddings from Gemini: {e}")
            raise
    
    @classmethod
    def from_config(cls, config: Dict[str, Any]) -> 'GeminiModel':
        """
        Create a Gemini model instance from a configuration dictionary.

        This factory method enables consistent model instantiation across the system
        based on configuration settings.
        
        Args:
            config: Configuration dictionary with model settings
            
        Returns:
            Configured GeminiModel instance
        """
        return cls(
            api_key=config.get("api_key"),
            model_name=config.get("model_name", "gemini-2.0-flash-exp"),
            max_tokens=config.get("max_tokens", 4096),
            temperature=config.get("temperature", 0.7),
            timeout=config.get("timeout", 120),
            max_retries=config.get("max_retries", 3),
            top_p=config.get("top_p"),
            top_k=config.get("top_k")
        )
