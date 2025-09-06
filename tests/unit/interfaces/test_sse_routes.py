"""
Tests for SSE Routes - Server-Sent Events Streaming

Purpose:
    Comprehensive tests for SSE endpoints including chat streaming,
    event updates, and system status monitoring.

Test Coverage:
    - SSE message formatting
    - Chat response streaming
    - Event update streaming
    - System status streaming
    - Error handling and timeouts
    - Connection management

Navigation Guide:
    1. test_format_* for message formatting tests
    2. test_stream_chat_* for chat streaming tests
    3. test_stream_events_* for event update tests
    4. test_stream_system_* for system status tests
"""

import pytest
import asyncio
import json
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from fastapi import Request, Query
from fastapi.responses import StreamingResponse

from de_onderbuik_v4.interfaces.api.routes.sse import (
    format_sse_message,
    stream_chat,
    stream_event_updates,
    stream_system_status
)


class TestSSEMessageFormatting:
    """Test suite for SSE message formatting utilities."""

    def test_format_sse_message_data_only(self):
        """Test SSE message formatting with data only."""
        data = {"type": "test", "content": "hello"}
        result = format_sse_message(data)
        
        expected = 'data: {"type": "test", "content": "hello"}\n\n'
        assert result == expected

    def test_format_sse_message_with_event(self):
        """Test SSE message formatting with event type."""
        data = {"content": "test message"}
        result = format_sse_message(data, "content")
        
        assert result.startswith("event: content\n")
        assert 'data: {"content": "test message"}\n\n' in result

    def test_format_sse_message_unicode(self):
        """Test SSE message formatting with Unicode characters."""
        data = {"message": "Hello 世界 🌍"}
        result = format_sse_message(data)
        
        # Should preserve Unicode characters
        assert "世界" in result
        assert "🌍" in result

    def test_format_sse_message_empty_data(self):
        """Test SSE message formatting with empty data."""
        result = format_sse_message({})
        assert result == "data: {}\n\n"

    def test_format_sse_message_complex_data(self):
        """Test SSE message formatting with complex nested data."""
        data = {
            "type": "response",
            "data": {
                "content": "Test message",
                "metadata": {
                    "tokens": 150,
                    "time_ms": 1200
                },
                "citations": [
                    {"url": "https://example.com", "title": "Example"}
                ]
            }
        }
        
        result = format_sse_message(data, "content")
        
        # Should be valid JSON in the data field
        lines = result.split('\n')
        data_line = next(line for line in lines if line.startswith('data: '))
        json_data = data_line[6:]  # Remove 'data: ' prefix
        
        parsed = json.loads(json_data)
        assert parsed["type"] == "response"
        assert parsed["data"]["content"] == "Test message"
        assert parsed["data"]["metadata"]["tokens"] == 150


class TestChatStreaming:
    """Test suite for chat response streaming."""

    @pytest.fixture
    def mock_request(self):
        """Create mock request object."""
        request = Mock(spec=Request)
        request.client = Mock()
        request.client.host = "192.168.1.1"
        request.is_disconnected = AsyncMock(return_value=False)
        return request

    @pytest.fixture
    def mock_queue_service(self):
        """Create mock queue service."""
        service = Mock()
        service.get_job_status = AsyncMock()
        return service

    @pytest.mark.asyncio
    async def test_stream_chat_job_complete_success(self, mock_request):
        """Test chat streaming with successful job completion."""
        job_id = "test_job_123"
        correlation_id = "test_corr_456"
        
        # Mock successful job result
        job_result = {
            "status": "complete",
            "result": {
                "response": "This is the AI response",
                "citations": [
                    {"url": "https://example.com", "title": "Example Source"}
                ],
                "follow_up_suggestions": ["What else?", "Tell me more"],
                "processing_time_ms": 1500,
                "tokens_used": 250,
                "cost_estimate": 0.005,
                "cache_hit": False
            }
        }
        
        with patch('de_onderbuik_v4.interfaces.api.routes.sse.QueueService') as MockQueueService:
            mock_service = MockQueueService.return_value
            mock_service.get_job_status.return_value = job_result
            
            response = await stream_chat(mock_request, job_id, correlation_id)
            
            assert isinstance(response, StreamingResponse)
            assert response.media_type == "text/event-stream"
            
            # Test response headers
            headers = response.headers
            assert headers["Cache-Control"] == "no-cache"
            assert headers["Connection"] == "keep-alive"

    @pytest.mark.asyncio
    async def test_stream_chat_job_not_found(self, mock_request):
        """Test chat streaming when job is not found."""
        job_id = "nonexistent_job"
        
        with patch('de_onderbuik_v4.interfaces.api.routes.sse.QueueService') as MockQueueService:
            mock_service = MockQueueService.return_value
            mock_service.get_job_status.return_value = None
            
            response = await stream_chat(mock_request, job_id)
            
            assert isinstance(response, StreamingResponse)
            
            # Collect streamed content
            content_chunks = []
            async for chunk in response.body_iterator:
                content_chunks.append(chunk)
            
            content = ''.join(content_chunks)
            assert "Job not found" in content
            assert "event: error" in content

    @pytest.mark.asyncio
    async def test_stream_chat_job_error(self, mock_request):
        """Test chat streaming when job fails."""
        job_id = "failed_job"
        
        job_result = {
            "status": "error",
            "error": "Processing failed due to timeout"
        }
        
        with patch('de_onderbuik_v4.interfaces.api.routes.sse.QueueService') as MockQueueService:
            mock_service = MockQueueService.return_value
            mock_service.get_job_status.return_value = job_result
            
            response = await stream_chat(mock_request, job_id)
            
            # Collect streamed content
            content_chunks = []
            async for chunk in response.body_iterator:
                content_chunks.append(chunk)
            
            content = ''.join(content_chunks)
            assert "Processing failed due to timeout" in content
            assert "event: error" in content

    @pytest.mark.asyncio
    async def test_stream_chat_progress_updates(self, mock_request):
        """Test chat streaming with progress updates."""
        job_id = "progress_job"
        
        # Mock progressive job updates
        job_updates = [
            {"status": "processing", "progress": 25},
            {"status": "processing", "progress": 50},
            {"status": "processing", "progress": 75},
            {"status": "complete", "result": {"response": "Done!"}}
        ]
        
        call_count = 0
        async def mock_get_job_status(job_id):
            nonlocal call_count
            if call_count < len(job_updates):
                result = job_updates[call_count]
                call_count += 1
                return result
            return job_updates[-1]  # Return final result
        
        with patch('de_onderbuik_v4.interfaces.api.routes.sse.QueueService') as MockQueueService:
            mock_service = MockQueueService.return_value
            mock_service.get_job_status.side_effect = mock_get_job_status
            
            response = await stream_chat(mock_request, job_id)
            
            # Collect streamed content
            content_chunks = []
            async for chunk in response.body_iterator:
                content_chunks.append(chunk)
            
            content = ''.join(content_chunks)
            
            # Should contain progress updates
            assert "event: progress" in content
            assert '"progress": 25' in content
            assert '"progress": 50' in content
            assert '"progress": 75' in content
            assert "event: done" in content

    @pytest.mark.asyncio
    async def test_stream_chat_client_disconnect(self, mock_request):
        """Test chat streaming when client disconnects."""
        job_id = "disconnect_job"
        
        # Mock client disconnection after first check
        disconnect_calls = 0
        async def mock_is_disconnected():
            nonlocal disconnect_calls
            disconnect_calls += 1
            return disconnect_calls > 1
        
        mock_request.is_disconnected = mock_is_disconnected
        
        with patch('de_onderbuik_v4.interfaces.api.routes.sse.QueueService') as MockQueueService:
            mock_service = MockQueueService.return_value
            mock_service.get_job_status.return_value = {"status": "processing"}
            
            response = await stream_chat(mock_request, job_id)
            
            # Should handle disconnection gracefully
            content_chunks = []
            async for chunk in response.body_iterator:
                content_chunks.append(chunk)
                # Limit to prevent infinite loop in test
                if len(content_chunks) > 10:
                    break

    @pytest.mark.asyncio
    async def test_stream_chat_timeout(self, mock_request):
        """Test chat streaming timeout handling."""
        job_id = "timeout_job"
        
        with patch('de_onderbuik_v4.interfaces.api.routes.sse.QueueService') as MockQueueService, \
             patch('asyncio.sleep', new_callable=AsyncMock) as mock_sleep:
            
            mock_service = MockQueueService.return_value
            mock_service.get_job_status.return_value = {"status": "processing"}
            
            # Mock sleep to speed up timeout
            mock_sleep.return_value = None
            
            response = await stream_chat(mock_request, job_id)
            
            # Collect streamed content
            content_chunks = []
            async for chunk in response.body_iterator:
                content_chunks.append(chunk)
            
            content = ''.join(content_chunks)
            assert "Request timeout" in content
            assert "event: error" in content

    @pytest.mark.asyncio
    async def test_stream_chat_exception_handling(self, mock_request):
        """Test chat streaming exception handling."""
        job_id = "exception_job"
        
        with patch('de_onderbuik_v4.interfaces.api.routes.sse.QueueService') as MockQueueService:
            mock_service = MockQueueService.return_value
            mock_service.get_job_status.side_effect = Exception("Database error")
            
            response = await stream_chat(mock_request, job_id)
            
            # Collect streamed content
            content_chunks = []
            async for chunk in response.body_iterator:
                content_chunks.append(chunk)
            
            content = ''.join(content_chunks)
            assert "Failed to get job status" in content
            assert "event: error" in content


class TestEventUpdatesStreaming:
    """Test suite for event updates streaming."""

    @pytest.fixture
    def mock_request(self):
        """Create mock request for event streaming."""
        request = Mock(spec=Request)
        request.is_disconnected = AsyncMock(return_value=False)
        return request

    @pytest.mark.asyncio
    async def test_stream_event_updates_connection(self, mock_request):
        """Test event updates stream connection."""
        event_ids = "event1,event2,event3"
        correlation_id = "test_corr"
        
        # Mock disconnection after a few iterations
        call_count = 0
        async def mock_is_disconnected():
            nonlocal call_count
            call_count += 1
            return call_count > 3
        
        mock_request.is_disconnected = mock_is_disconnected
        
        with patch('asyncio.sleep', new_callable=AsyncMock) as mock_sleep:
            mock_sleep.return_value = None
            
            response = await stream_event_updates(mock_request, event_ids, correlation_id)
            
            assert isinstance(response, StreamingResponse)
            
            # Collect first few chunks
            content_chunks = []
            async for chunk in response.body_iterator:
                content_chunks.append(chunk)
                if len(content_chunks) >= 3:
                    break
            
            content = ''.join(content_chunks)
            assert "event: connected" in content
            assert "event1,event2,event3" in content

    @pytest.mark.asyncio
    async def test_stream_event_updates_heartbeat(self, mock_request):
        """Test event updates heartbeat functionality."""
        # Mock quick disconnection to test heartbeat
        call_count = 0
        async def mock_is_disconnected():
            nonlocal call_count
            call_count += 1
            return call_count > 2
        
        mock_request.is_disconnected = mock_is_disconnected
        
        with patch('asyncio.sleep', new_callable=AsyncMock) as mock_sleep:
            mock_sleep.return_value = None
            
            response = await stream_event_updates(mock_request)
            
            content_chunks = []
            async for chunk in response.body_iterator:
                content_chunks.append(chunk)
                if len(content_chunks) >= 3:
                    break
            
            content = ''.join(content_chunks)
            # Should contain heartbeat messages
            assert "event: heartbeat" in content or "event: connected" in content


class TestSystemStatusStreaming:
    """Test suite for system status streaming."""

    @pytest.fixture
    def mock_request(self):
        """Create mock request for system status."""
        request = Mock(spec=Request)
        request.is_disconnected = AsyncMock(return_value=False)
        return request

    @pytest.mark.asyncio
    async def test_stream_system_status_connection(self, mock_request):
        """Test system status stream connection."""
        correlation_id = "status_corr"
        
        # Mock disconnection after a few iterations
        call_count = 0
        async def mock_is_disconnected():
            nonlocal call_count
            call_count += 1
            return call_count > 2
        
        mock_request.is_disconnected = mock_is_disconnected
        
        with patch('asyncio.sleep', new_callable=AsyncMock) as mock_sleep:
            mock_sleep.return_value = None
            
            response = await stream_system_status(mock_request, correlation_id)
            
            assert isinstance(response, StreamingResponse)
            
            content_chunks = []
            async for chunk in response.body_iterator:
                content_chunks.append(chunk)
                if len(content_chunks) >= 3:
                    break
            
            content = ''.join(content_chunks)
            assert "event: connected" in content
            assert "event: system_status" in content

    @pytest.mark.asyncio
    async def test_stream_system_status_data_format(self, mock_request):
        """Test system status data format."""
        call_count = 0
        async def mock_is_disconnected():
            nonlocal call_count
            call_count += 1
            return call_count > 2
        
        mock_request.is_disconnected = mock_is_disconnected
        
        with patch('asyncio.sleep', new_callable=AsyncMock) as mock_sleep:
            mock_sleep.return_value = None
            
            response = await stream_system_status(mock_request)
            
            content_chunks = []
            async for chunk in response.body_iterator:
                content_chunks.append(chunk)
                if len(content_chunks) >= 3:
                    break
            
            content = ''.join(content_chunks)
            
            # Should contain system status data
            if "system_status" in content:
                assert "healthy" in content
                assert "uptime_seconds" in content
                assert "memory_usage_mb" in content


class TestSSEErrorHandling:
    """Test error handling across all SSE endpoints."""

    @pytest.fixture
    def mock_request(self):
        """Create mock request that can simulate errors."""
        request = Mock(spec=Request)
        request.client = Mock()
        request.client.host = "192.168.1.1"
        request.is_disconnected = AsyncMock(return_value=False)
        return request

    @pytest.mark.asyncio
    async def test_stream_chat_queue_service_error(self, mock_request):
        """Test chat streaming when QueueService initialization fails."""
        job_id = "test_job"
        
        with patch('de_onderbuik_v4.interfaces.api.routes.sse.QueueService') as MockQueueService:
            MockQueueService.side_effect = Exception("Service unavailable")
            
            response = await stream_chat(mock_request, job_id)
            
            content_chunks = []
            async for chunk in response.body_iterator:
                content_chunks.append(chunk)
            
            content = ''.join(content_chunks)
            assert "event: error" in content
            assert "Stream error" in content

    @pytest.mark.asyncio
    async def test_stream_event_updates_exception(self, mock_request):
        """Test event updates streaming exception handling."""
        with patch('asyncio.sleep', side_effect=Exception("Async error")):
            response = await stream_event_updates(mock_request)
            
            content_chunks = []
            async for chunk in response.body_iterator:
                content_chunks.append(chunk)
                # Limit chunks to prevent infinite loop
                if len(content_chunks) > 5:
                    break
            
            content = ''.join(content_chunks)
            # Should handle exception gracefully
            assert "event: connected" in content or "event: error" in content

    @pytest.mark.asyncio
    async def test_stream_system_status_exception(self, mock_request):
        """Test system status streaming exception handling."""
        with patch('asyncio.sleep', side_effect=Exception("System error")):
            response = await stream_system_status(mock_request)
            
            content_chunks = []
            async for chunk in response.body_iterator:
                content_chunks.append(chunk)
                if len(content_chunks) > 5:
                    break
            
            content = ''.join(content_chunks)
            # Should handle exception gracefully
            assert "event: connected" in content or "event: error" in content


class TestSSEPerformance:
    """Performance tests for SSE endpoints."""

    @pytest.fixture
    def mock_request(self):
        """Create mock request for performance testing."""
        request = Mock(spec=Request)
        request.client = Mock()
        request.client.host = "192.168.1.1"
        request.is_disconnected = AsyncMock(return_value=False)
        return request

    @pytest.mark.asyncio
    async def test_message_formatting_performance(self):
        """Test SSE message formatting performance."""
        import time
        
        data = {
            "type": "content",
            "content": "Test message " * 100,  # Large content
            "metadata": {"tokens": 500, "time": 1000}
        }
        
        start_time = time.time()
        for _ in range(1000):
            result = format_sse_message(data, "content")
        end_time = time.time()
        
        # Should format messages quickly
        assert (end_time - start_time) < 1.0

    @pytest.mark.asyncio
    async def test_concurrent_streaming_simulation(self, mock_request):
        """Test behavior under simulated concurrent connections."""
        job_id = "concurrent_job"
        
        # Mock job that completes quickly
        job_result = {
            "status": "complete",
            "result": {"response": "Quick response"}
        }
        
        with patch('de_onderbuik_v4.interfaces.api.routes.sse.QueueService') as MockQueueService:
            mock_service = MockQueueService.return_value
            mock_service.get_job_status.return_value = job_result
            
            # Simulate multiple concurrent streams
            tasks = []
            for _ in range(5):
                task = asyncio.create_task(stream_chat(mock_request, job_id))
                tasks.append(task)
            
            # Wait for all streams to complete
            responses = await asyncio.gather(*tasks)
            
            # All should be successful
            assert len(responses) == 5
            for response in responses:
                assert isinstance(response, StreamingResponse)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
