"""
Multi-provider LLM client for OptoLeads.

Supports Gemini, OpenRouter, and LM Studio with unified interface.
"""

import os
from typing import Optional, Dict, Any, Literal
from datetime import datetime
import time

# LLM provider imports
import google.generativeai as genai
from openai import OpenAI


LLMProvider = Literal["gemini", "openrouter", "lm_studio"]


class LLMClient:
    """
    Unified LLM client supporting multiple providers.

    Providers:
    - Gemini: Google's Gemini models via google-generativeai
    - OpenRouter: Multiple models via OpenRouter API (OpenAI-compatible)
    - LM Studio: Local models via LM Studio server (OpenAI-compatible)

    Example:
        >>> client = LLMClient(provider="gemini")
        >>> response = client.call("What is optogenetics?")
        >>> print(response)
    """

    def __init__(
        self,
        provider: LLMProvider = "gemini",
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        **kwargs
    ):
        """
        Initialize LLM client.

        Args:
            provider: LLM provider to use
            model: Model name (if None, uses default from config)
            api_key: API key (if None, loads from environment)
            **kwargs: Additional provider-specific configuration
        """
        self.provider = provider
        self.model = model
        self.api_key = api_key
        self.kwargs = kwargs

        # Initialize provider-specific client
        if provider == "gemini":
            self._init_gemini()
        elif provider == "openrouter":
            self._init_openrouter()
        elif provider == "lm_studio":
            self._init_lm_studio()
        else:
            raise ValueError(f"Unknown provider: {provider}")

    def _init_gemini(self):
        """Initialize Gemini client."""
        # Get API key
        if self.api_key is None:
            self.api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")

        if not self.api_key:
            raise ValueError("Gemini requires GOOGLE_API_KEY or GEMINI_API_KEY")

        # Configure Gemini
        genai.configure(api_key=self.api_key)

        # Set default model
        if self.model is None:
            self.model = os.getenv("GEMINI_MODEL_NAME", "gemini-1.5-flash-latest")

        # Create model instance
        self.client = genai.GenerativeModel(self.model)

    def _init_openrouter(self):
        """Initialize OpenRouter client."""
        # Get API key
        if self.api_key is None:
            self.api_key = os.getenv("OPENROUTER_API_KEY")

        if not self.api_key:
            raise ValueError("OpenRouter requires OPENROUTER_API_KEY")

        # Set default model
        if self.model is None:
            self.model = os.getenv("OPENROUTER_MODEL_NAME", "qwen/qwen3-30b-a3b")

        # Create OpenAI client pointing to OpenRouter
        self.client = OpenAI(
            api_key=self.api_key,
            base_url="https://openrouter.ai/api/v1"
        )

    def _init_lm_studio(self):
        """Initialize LM Studio client."""
        # LM Studio doesn't require API key
        self.api_key = "lm-studio"

        # Set default model
        if self.model is None:
            self.model = os.getenv("LM_STUDIO_MODEL_NAME", "local-model")

        # Get LM Studio host
        lm_studio_host = os.getenv("LM_STUDIO_HOST", "http://localhost:1234")

        # Create OpenAI client pointing to LM Studio
        self.client = OpenAI(
            api_key=self.api_key,
            base_url=f"{lm_studio_host}/v1"
        )

    def call(
        self,
        prompt: str,
        system: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> str:
        """
        Call LLM with prompt.

        Args:
            prompt: User prompt
            system: System message (optional)
            temperature: Sampling temperature (0-1)
            max_tokens: Maximum tokens to generate
            **kwargs: Additional provider-specific parameters

        Returns:
            Generated text response

        Example:
            >>> client = LLMClient(provider="gemini")
            >>> response = client.call("Explain optogenetics", temperature=0.5)
        """
        if self.provider == "gemini":
            return self._call_gemini(prompt, system, temperature, max_tokens, **kwargs)
        elif self.provider in ["openrouter", "lm_studio"]:
            return self._call_openai_compatible(prompt, system, temperature, max_tokens, **kwargs)
        else:
            raise ValueError(f"Unknown provider: {self.provider}")

    def _call_gemini(
        self,
        prompt: str,
        system: Optional[str],
        temperature: float,
        max_tokens: Optional[int],
        **kwargs
    ) -> str:
        """Call Gemini API."""
        # Combine system and user prompt if system is provided
        if system:
            full_prompt = f"{system}\n\n{prompt}"
        else:
            full_prompt = prompt

        # Generate response
        response = self.client.generate_content(
            full_prompt,
            generation_config=genai.GenerationConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
                **kwargs
            )
        )

        # Rate limiting delay (Gemini specific)
        delay = float(os.getenv("GEMINI_API_CALL_DELAY_SECONDS", "2.5"))
        time.sleep(delay)

        return response.text

    def _call_openai_compatible(
        self,
        prompt: str,
        system: Optional[str],
        temperature: float,
        max_tokens: Optional[int],
        **kwargs
    ) -> str:
        """Call OpenAI-compatible API (OpenRouter or LM Studio)."""
        # Build messages
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        # Call API
        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs
        )

        return response.choices[0].message.content

    def call_with_metadata(
        self,
        prompt: str,
        system: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Call LLM and return response with metadata.

        Args:
            prompt: User prompt
            system: System message (optional)
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            **kwargs: Additional parameters

        Returns:
            Dict with 'text', 'provider', 'model', 'timestamp', 'input_text', 'output_text'

        Example:
            >>> client = LLMClient(provider="gemini")
            >>> result = client.call_with_metadata("What is optogenetics?")
            >>> print(f"Model: {result['model']}, Response: {result['text']}")
        """
        start_time = datetime.utcnow()

        # Get response
        text = self.call(prompt, system, temperature, max_tokens, **kwargs)

        # Build input text (for token counting)
        input_text = f"{system}\n\n{prompt}" if system else prompt

        return {
            "text": text,
            "provider": self.provider,
            "model": self.model,
            "timestamp": start_time,
            "input_text": input_text,
            "output_text": text,
        }


def call_llm(
    prompt: str,
    provider: LLMProvider = "gemini",
    model: Optional[str] = None,
    system: Optional[str] = None,
    temperature: float = 0.7,
    **kwargs
) -> str:
    """
    Convenience function to call LLM.

    Args:
        prompt: User prompt
        provider: LLM provider
        model: Model name (optional)
        system: System message (optional)
        temperature: Sampling temperature
        **kwargs: Additional parameters

    Returns:
        Generated text response

    Example:
        >>> response = call_llm("What is optogenetics?", provider="gemini")
        >>> print(response)
    """
    client = LLMClient(provider=provider, model=model)
    return client.call(prompt, system=system, temperature=temperature, **kwargs)
