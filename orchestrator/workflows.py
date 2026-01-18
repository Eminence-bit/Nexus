"""
Workflow engine module.

Provides DAG-based workflow execution with parallel step execution.
"""

from typing import List, Dict, Any, Optional, Set, Tuple
from dataclasses import dataclass, field
from collections import defaultdict, deque
import asyncio
import time
import logging
import uuid


class WorkflowCancellationError(Exception):
    """Exception raised when workflow is cancelled."""
    pass


class WorkflowValidationError(Exception):
    """Exception raised when workflow validation fails."""
    pass


@dataclass
class WorkflowStep:
    """A single step in a workflow."""
    id: str
    command: str
    dependencies: Dict[str, str] = field(default_factory=dict)
    timeout_ms: Optional[int] = None
    retry_count: int = 0


@dataclass
class Workflow:
    """A multi-step workflow definition."""
    name: str
    steps: List[WorkflowStep]
    error_handler: Optional[str] = None


@dataclass
class WorkflowExecution:
    """Tracks a running workflow execution."""
    workflow_id: str
    workflow: Workflow
    start_time: float
    tasks: Dict[str, asyncio.Task] = field(default_factory=dict)
    cancelled: bool = False
    cancellation_event: asyncio.Event = field(default_factory=asyncio.Event)


@dataclass
class WorkflowResult:
    """Result of workflow execution."""
    success: bool
    results: Dict[str, Any]
    execution_time_ms: int = 0
    error: Optional[str] = None
    failed_step: Optional[str] = None
    cancelled: bool = False


class WorkflowDAGBuilder:
    """Builds and validates workflow DAGs."""
    
    def __init__(self):
        pass
    
    def parse_workflow(self, workflow_def: Dict[str, Any]) -> Workflow:
        """
        Parse workflow definition from dictionary format.
        
        Args:
            workflow_def: Dictionary containing workflow definition
            
        Returns:
            Parsed Workflow object
            
        Raises:
            WorkflowValidationError: If workflow definition is invalid
        """
        if not isinstance(workflow_def, dict):
            raise WorkflowValidationError("Workflow definition must be a dictionary")
        
        if "name" not in workflow_def:
            raise WorkflowValidationError("Workflow must have a 'name' field")
        
        if "steps" not in workflow_def:
            raise WorkflowValidationError("Workflow must have a 'steps' field")
        
        name = workflow_def["name"]
        error_handler = workflow_def.get("error_handler")
        
        # Parse steps
        steps = []
        for step_def in workflow_def["steps"]:
            step = self._parse_step(step_def)
            steps.append(step)
        
        workflow = Workflow(name=name, steps=steps, error_handler=error_handler)
        
        # Validate the workflow structure
        self.validate_workflow(workflow)
        
        return workflow
    
    def _parse_step(self, step_def: Dict[str, Any]) -> WorkflowStep:
        """Parse a single workflow step definition."""
        if not isinstance(step_def, dict):
            raise WorkflowValidationError("Step definition must be a dictionary")
        
        if "id" not in step_def:
            raise WorkflowValidationError("Step must have an 'id' field")
        
        if "command" not in step_def:
            raise WorkflowValidationError("Step must have a 'command' field")
        
        return WorkflowStep(
            id=step_def["id"],
            command=step_def["command"],
            dependencies=step_def.get("dependencies", {}),
            timeout_ms=step_def.get("timeout_ms"),
            retry_count=step_def.get("retry_count", 0)
        )
    
    def build_dependency_graph(self, workflow: Workflow) -> Dict[str, Set[str]]:
        """
        Build dependency graph from workflow steps.
        
        Args:
            workflow: The workflow to build graph for
            
        Returns:
            Dictionary mapping step_id -> set of step_ids it depends on
        """
        graph = {}
        step_ids = {step.id for step in workflow.steps}
        
        for step in workflow.steps:
            dependencies = set()
            
            # Extract dependency step IDs from the dependencies dict values
            for dep_step_id in step.dependencies.values():
                if dep_step_id not in step_ids:
                    raise WorkflowValidationError(
                        f"Step '{step.id}' depends on non-existent step '{dep_step_id}'"
                    )
                dependencies.add(dep_step_id)
            
            graph[step.id] = dependencies
        
        return graph
    
    def validate_workflow(self, workflow: Workflow) -> None:
        """
        Validate workflow structure for correctness.
        
        Args:
            workflow: The workflow to validate
            
        Raises:
            WorkflowValidationError: If workflow is invalid
        """
        if not workflow.steps:
            raise WorkflowValidationError("Workflow must have at least one step")
        
        # Check for duplicate step IDs
        step_ids = [step.id for step in workflow.steps]
        if len(step_ids) != len(set(step_ids)):
            raise WorkflowValidationError("Workflow contains duplicate step IDs")
        
        # Build dependency graph and check for cycles
        graph = self.build_dependency_graph(workflow)
        self._check_for_cycles(graph)
        
        # Validate that all dependencies exist
        step_id_set = set(step_ids)
        for step in workflow.steps:
            for dep_step_id in step.dependencies.values():
                if dep_step_id not in step_id_set:
                    raise WorkflowValidationError(
                        f"Step '{step.id}' depends on non-existent step '{dep_step_id}'"
                    )
    
    def _check_for_cycles(self, graph: Dict[str, Set[str]]) -> None:
        """
        Check for cycles in the dependency graph using DFS.
        
        Args:
            graph: Dependency graph
            
        Raises:
            WorkflowValidationError: If cycle is detected
        """
        # States: 0 = unvisited, 1 = visiting, 2 = visited
        state = {node: 0 for node in graph}
        
        def dfs(node: str, path: List[str]) -> None:
            if state[node] == 1:  # Currently visiting - cycle detected
                cycle_start = path.index(node)
                cycle = path[cycle_start:] + [node]
                raise WorkflowValidationError(f"Cycle detected: {' -> '.join(cycle)}")
            
            if state[node] == 2:  # Already visited
                return
            
            state[node] = 1  # Mark as visiting
            path.append(node)
            
            for neighbor in graph[node]:
                dfs(neighbor, path)
            
            path.pop()
            state[node] = 2  # Mark as visited
        
        for node in graph:
            if state[node] == 0:
                dfs(node, [])
    
    def topological_sort(self, workflow: Workflow) -> List[List[WorkflowStep]]:
        """
        Perform topological sort to determine execution levels.
        
        Args:
            workflow: The workflow to sort
            
        Returns:
            List of levels, where each level contains steps that can run in parallel
        """
        # Build dependency graph
        graph = self.build_dependency_graph(workflow)
        
        # Create step lookup
        step_lookup = {step.id: step for step in workflow.steps}
        
        # Calculate in-degrees
        in_degree = {step_id: 0 for step_id in graph}
        for step_id in graph:
            for dep in graph[step_id]:
                in_degree[step_id] += 1
        
        # Initialize queue with steps that have no dependencies
        queue = deque([step_id for step_id, degree in in_degree.items() if degree == 0])
        levels = []
        
        while queue:
            # Process all steps at current level
            current_level = []
            level_size = len(queue)
            
            for _ in range(level_size):
                step_id = queue.popleft()
                current_level.append(step_lookup[step_id])
                
                # Reduce in-degree for dependent steps
                for other_step_id in graph:
                    if step_id in graph[other_step_id]:
                        in_degree[other_step_id] -= 1
                        if in_degree[other_step_id] == 0:
                            queue.append(other_step_id)
            
            if current_level:
                levels.append(current_level)
        
        # Check if all steps were processed (no cycles)
        processed_count = sum(len(level) for level in levels)
        if processed_count != len(workflow.steps):
            raise WorkflowValidationError("Workflow contains cycles or unreachable steps")
        
        return levels


class WorkflowManager:
    """Manages workflow execution with DAG-based parallelism."""

    def __init__(self):
        self.active_executions: Dict[str, WorkflowExecution] = {}
        self.dag_builder = WorkflowDAGBuilder()
        self.logger = logging.getLogger(__name__)

    def parse_workflow(self, workflow_def: Dict[str, Any]) -> Workflow:
        """
        Parse workflow definition using the DAG builder.
        
        Args:
            workflow_def: Dictionary containing workflow definition
            
        Returns:
            Parsed and validated Workflow object
        """
        return self.dag_builder.parse_workflow(workflow_def)

    async def execute(
        self, workflow: Workflow, context: Dict[str, Any], workflow_id: Optional[str] = None
    ) -> WorkflowResult:
        """
        Execute a workflow with parallel step execution.

        Args:
            workflow: The workflow to execute
            context: System context
            workflow_id: Optional workflow ID for tracking (auto-generated if not provided)

        Returns:
            WorkflowResult with execution details
        """
        if workflow_id is None:
            workflow_id = str(uuid.uuid4())
        
        start_time = time.time()
        
        # Create workflow execution tracker
        execution = WorkflowExecution(
            workflow_id=workflow_id,
            workflow=workflow,
            start_time=start_time
        )
        self.active_executions[workflow_id] = execution
        
        # Log workflow start with detailed information
        self.logger.info(f"Starting workflow '{workflow.name}' (ID: {workflow_id})")
        self.logger.info(f"Workflow has {len(workflow.steps)} steps: {[step.id for step in workflow.steps]}")
        if workflow.error_handler:
            self.logger.info(f"Error handler configured: {workflow.error_handler}")
        
        try:
            # Build dependency graph and get execution levels
            levels = self.dag_builder.topological_sort(workflow)
            
            self.logger.info(f"Workflow '{workflow.name}' (ID: {workflow_id}) organized into {len(levels)} execution levels")
            for level_idx, level in enumerate(levels):
                step_ids = [step.id for step in level]
                self.logger.debug(f"Level {level_idx + 1}: {step_ids}")

            # Execute in topological order with parallelism
            results = {}
            
            for level_idx, level in enumerate(levels):
                level_start_time = time.time()
                
                # Check for cancellation before each level
                if execution.cancelled:
                    self.logger.info(f"Workflow '{workflow_id}' was cancelled before level {level_idx + 1}")
                    raise WorkflowCancellationError(f"Workflow '{workflow_id}' was cancelled")
                
                self.logger.info(f"Executing level {level_idx + 1}/{len(levels)} with {len(level)} parallel steps: {[step.id for step in level]}")
                
                # Execute all tasks in this level in parallel
                tasks = []
                for step in level:
                    task = asyncio.create_task(
                        self._execute_step_with_cancellation(step, results, context, execution)
                    )
                    execution.tasks[step.id] = task
                    tasks.append(task)
                
                # Wait for all tasks in this level to complete or be cancelled
                try:
                    level_results = await asyncio.gather(*tasks, return_exceptions=True)
                except asyncio.CancelledError:
                    self.logger.info(f"Level {level_idx + 1} tasks were cancelled")
                    raise WorkflowCancellationError(f"Workflow '{workflow_id}' was cancelled")

                # Check for failures and handle them
                for step, result in zip(level, level_results):
                    if isinstance(result, asyncio.CancelledError):
                        self.logger.info(f"Step '{step.id}' was cancelled")
                        raise WorkflowCancellationError(f"Workflow '{workflow_id}' was cancelled")
                    elif isinstance(result, Exception):
                        self.logger.error(f"Step '{step.id}' failed with error: {result}")
                        return await self._handle_error(step, result, workflow, results, start_time, workflow_id)
                    
                    results[step.id] = result
                    self.logger.info(f"Step '{step.id}' completed successfully")
                
                # Clear completed tasks from tracking
                for step in level:
                    if step.id in execution.tasks:
                        del execution.tasks[step.id]
                
                level_time_ms = int((time.time() - level_start_time) * 1000)
                self.logger.info(f"Level {level_idx + 1} completed in {level_time_ms}ms")

            execution_time_ms = int((time.time() - start_time) * 1000)
            self.logger.info(f"Workflow '{workflow.name}' (ID: {workflow_id}) completed successfully in {execution_time_ms}ms")
            self.logger.info(f"Workflow results: {len(results)} steps completed successfully")
            
            return WorkflowResult(
                success=True, 
                results=results,
                execution_time_ms=execution_time_ms
            )

        except WorkflowCancellationError:
            execution_time_ms = int((time.time() - start_time) * 1000)
            self.logger.info(f"Workflow '{workflow.name}' (ID: {workflow_id}) was cancelled after {execution_time_ms}ms")
            return WorkflowResult(
                success=False,
                results=results,
                error=f"Workflow '{workflow_id}' was cancelled",
                execution_time_ms=execution_time_ms,
                cancelled=True
            )
        except Exception as e:
            execution_time_ms = int((time.time() - start_time) * 1000)
            self.logger.error(f"Workflow '{workflow.name}' (ID: {workflow_id}) failed after {execution_time_ms}ms: {e}")
            return WorkflowResult(
                success=False,
                results=results,
                error=str(e),
                execution_time_ms=execution_time_ms
            )
        finally:
            # Clean up workflow execution tracking
            if workflow_id in self.active_executions:
                del self.active_executions[workflow_id]
                self.logger.debug(f"Cleaned up execution tracking for workflow '{workflow_id}'")

    async def _execute_step_with_cancellation(
        self, step: WorkflowStep, deps: Dict[str, Any], context: Dict[str, Any], execution: WorkflowExecution
    ) -> Any:
        """Execute a single workflow step with cancellation support."""
        step_start_time = time.time()
        self.logger.info(f"Starting step '{step.id}': {step.command}")
        
        # Log step configuration
        if step.dependencies:
            self.logger.debug(f"Step '{step.id}' dependencies: {step.dependencies}")
        if step.timeout_ms:
            self.logger.debug(f"Step '{step.id}' timeout: {step.timeout_ms}ms")
        if step.retry_count > 0:
            self.logger.debug(f"Step '{step.id}' retry count: {step.retry_count}")
        
        try:
            # Check for cancellation before starting
            if execution.cancelled:
                raise asyncio.CancelledError()
            
            result = await self._execute_step_with_cancellation_check(step, deps, context, execution)
            step_time_ms = int((time.time() - step_start_time) * 1000)
            self.logger.info(f"Step '{step.id}' completed successfully in {step_time_ms}ms")
            return result
        except asyncio.CancelledError:
            step_time_ms = int((time.time() - step_start_time) * 1000)
            self.logger.info(f"Step '{step.id}' was cancelled after {step_time_ms}ms")
            raise
        except Exception as e:
            step_time_ms = int((time.time() - step_start_time) * 1000)
            self.logger.error(f"Step '{step.id}' failed after {step_time_ms}ms: {e}")
            raise

    async def _execute_step_with_cancellation_check(
        self, step: WorkflowStep, deps: Dict[str, Any], context: Dict[str, Any], execution: WorkflowExecution
    ) -> Any:
        """Execute a single workflow step with periodic cancellation checks."""
        # Resolve dependencies - wait for dependent steps to complete
        inputs = {}
        for input_name, dep_step_id in step.dependencies.items():
            if dep_step_id not in deps:
                raise ValueError(f"Dependency '{dep_step_id}' not found for step '{step.id}'")
            inputs[input_name] = deps[dep_step_id]

        # Apply timeout if specified
        if step.timeout_ms:
            timeout_seconds = step.timeout_ms / 1000.0
            try:
                # Create a task that can be cancelled
                command_task = asyncio.create_task(
                    self._execute_command_with_cancellation(step, inputs, context, execution)
                )
                
                # Wait for either completion or timeout
                return await asyncio.wait_for(command_task, timeout=timeout_seconds)
            except asyncio.TimeoutError:
                # Cancel the command task on timeout
                command_task.cancel()
                try:
                    await command_task
                except asyncio.CancelledError:
                    pass
                raise Exception(f"Step '{step.id}' timed out after {step.timeout_ms}ms")
        else:
            return await self._execute_command_with_cancellation(step, inputs, context, execution)

    async def _execute_command_with_cancellation(
        self, step: WorkflowStep, inputs: Dict[str, Any], context: Dict[str, Any], execution: WorkflowExecution
    ) -> Any:
        """Execute the actual command for a workflow step with cancellation support."""
        # Check for cancellation before execution
        if execution.cancelled:
            raise asyncio.CancelledError()
        
        # TODO: Execute via Rust execution engine
        # For now, simulate execution with periodic cancellation checks
        total_sleep_time = 0.01  # 10ms simulation
        check_interval = 0.002   # Check every 2ms
        
        while total_sleep_time > 0:
            if execution.cancelled:
                raise asyncio.CancelledError()
            
            sleep_time = min(check_interval, total_sleep_time)
            await asyncio.sleep(sleep_time)
            total_sleep_time -= sleep_time
        
        return {
            "status": "completed",
            "step_id": step.id,
            "command": step.command,
            "inputs": inputs,
            "context_keys": list(context.keys()) if context else []
        }

    async def _handle_error(
        self, 
        failed_step: WorkflowStep, 
        error: Exception, 
        workflow: Workflow,
        partial_results: Dict[str, Any],
        start_time: float,
        workflow_id: str
    ) -> WorkflowResult:
        """Handle workflow step error with recovery logic."""
        execution_time_ms = int((time.time() - start_time) * 1000)
        
        self.logger.error(f"Workflow '{workflow.name}' (ID: {workflow_id}) - Step '{failed_step.id}' failed: {error}")
        
        # Try retry logic first if configured
        if failed_step.retry_count > 0:
            self.logger.info(f"Attempting retry for step '{failed_step.id}' (retries remaining: {failed_step.retry_count})")
            try:
                retry_result = await self._retry_step(failed_step, partial_results, {}, workflow_id)
                if retry_result is not None:
                    self.logger.info(f"Step '{failed_step.id}' succeeded on retry")
                    return WorkflowResult(
                        success=True,
                        results={**partial_results, failed_step.id: retry_result},
                        execution_time_ms=int((time.time() - start_time) * 1000)
                    )
            except Exception as retry_error:
                self.logger.error(f"Retry failed for step '{failed_step.id}': {retry_error}")
                error = retry_error  # Use the retry error for further processing
        
        # Execute error handler if defined
        if workflow.error_handler:
            self.logger.info(f"Executing error handler '{workflow.error_handler}' for failed step '{failed_step.id}'")
            try:
                error_result = await self._execute_error_handler(workflow.error_handler, failed_step, error, partial_results)
                self.logger.info(f"Error handler completed successfully: {error_result}")
                
                # Error handler succeeded, but workflow still failed
                partial_results["_error_handler_result"] = error_result
            except Exception as handler_error:
                self.logger.error(f"Error handler '{workflow.error_handler}' failed: {handler_error}")
                partial_results["_error_handler_error"] = str(handler_error)

        return WorkflowResult(
            success=False,
            results=partial_results,
            error=f"Step '{failed_step.id}' failed: {str(error)}",
            failed_step=failed_step.id,
            execution_time_ms=execution_time_ms
        )

    async def _execute_error_handler(
        self, error_handler: str, failed_step: WorkflowStep, error: Exception, partial_results: Dict[str, Any]
    ) -> Any:
        """Execute error recovery step."""
        self.logger.info(f"Executing error handler: {error_handler}")
        
        # Create a temporary step for the error handler
        handler_step = WorkflowStep(
            id=f"_error_handler_{failed_step.id}",
            command=error_handler,
            timeout_ms=30000  # 30 second timeout for error handlers
        )
        
        # Create a mock execution context for the error handler
        mock_execution = WorkflowExecution(
            workflow_id=f"error_handler_{failed_step.id}",
            workflow=Workflow(name="error_handler", steps=[handler_step]),
            start_time=time.time()
        )
        
        try:
            # Execute the error handler with context about the failure
            error_context = {
                "failed_step_id": failed_step.id,
                "failed_command": failed_step.command,
                "error_message": str(error),
                "partial_results": partial_results
            }
            
            result = await self._execute_command_with_cancellation(
                handler_step, {}, error_context, mock_execution
            )
            
            return {
                "status": "error_handled",
                "failed_step": failed_step.id,
                "error": str(error),
                "handler": error_handler,
                "handler_result": result
            }
        except Exception as handler_error:
            self.logger.error(f"Error handler execution failed: {handler_error}")
            raise Exception(f"Error handler '{error_handler}' failed: {str(handler_error)}")

    async def _retry_step(
        self, step: WorkflowStep, deps: Dict[str, Any], context: Dict[str, Any], workflow_id: str
    ) -> Any:
        """Retry a failed workflow step with exponential backoff."""
        max_retries = step.retry_count
        base_delay = 0.1  # 100ms base delay
        
        for attempt in range(1, max_retries + 1):
            try:
                self.logger.info(f"Retry attempt {attempt}/{max_retries} for step '{step.id}'")
                
                # Create a mock execution context for retry
                mock_execution = WorkflowExecution(
                    workflow_id=f"retry_{workflow_id}_{step.id}",
                    workflow=Workflow(name="retry", steps=[step]),
                    start_time=time.time()
                )
                
                # Execute the step
                result = await self._execute_command_with_cancellation(step, deps, context, mock_execution)
                
                self.logger.info(f"Step '{step.id}' succeeded on retry attempt {attempt}")
                return result
                
            except Exception as retry_error:
                self.logger.warning(f"Retry attempt {attempt}/{max_retries} failed for step '{step.id}': {retry_error}")
                
                if attempt < max_retries:
                    # Exponential backoff: 100ms, 200ms, 400ms, 800ms, etc.
                    delay = base_delay * (2 ** (attempt - 1))
                    self.logger.info(f"Waiting {delay:.3f}s before next retry attempt")
                    await asyncio.sleep(delay)
                else:
                    # All retries exhausted
                    self.logger.error(f"All {max_retries} retry attempts failed for step '{step.id}'")
                    raise retry_error
        
        # This should never be reached, but just in case
        raise Exception(f"Retry logic failed unexpectedly for step '{step.id}'")

    def cancel_workflow(self, workflow_id: str) -> bool:
        """
        Cancel a running workflow.
        
        Args:
            workflow_id: ID of the workflow to cancel
            
        Returns:
            True if workflow was found and cancelled, False if not found
        """
        if workflow_id not in self.active_executions:
            self.logger.warning(f"Cannot cancel workflow '{workflow_id}': not found in active executions")
            return False
        
        execution = self.active_executions[workflow_id]
        
        if execution.cancelled:
            self.logger.info(f"Workflow '{workflow_id}' is already cancelled")
            return True
        
        self.logger.info(f"Cancelling workflow '{workflow_id}' with {len(execution.tasks)} active tasks")
        
        # Mark as cancelled
        execution.cancelled = True
        execution.cancellation_event.set()
        
        # Cancel all active tasks
        cancelled_count = 0
        for step_id, task in execution.tasks.items():
            if not task.done():
                self.logger.debug(f"Cancelling task for step '{step_id}'")
                task.cancel()
                cancelled_count += 1
        
        self.logger.info(f"Cancelled {cancelled_count} active tasks for workflow '{workflow_id}'")
        return True
    
    def get_active_workflows(self) -> Dict[str, Dict[str, Any]]:
        """
        Get information about all active workflow executions.
        
        Returns:
            Dictionary mapping workflow_id to workflow info
        """
        active_info = {}
        
        for workflow_id, execution in self.active_executions.items():
            active_info[workflow_id] = {
                "workflow_name": execution.workflow.name,
                "start_time": execution.start_time,
                "running_time_ms": int((time.time() - execution.start_time) * 1000),
                "active_tasks": len(execution.tasks),
                "task_ids": list(execution.tasks.keys()),
                "cancelled": execution.cancelled
            }
        
        return active_info
    
    def is_workflow_active(self, workflow_id: str) -> bool:
        """
        Check if a workflow is currently active.
        
        Args:
            workflow_id: ID of the workflow to check
            
        Returns:
            True if workflow is active, False otherwise
        """
        return workflow_id in self.active_executions
    
    async def wait_for_workflow_completion(self, workflow_id: str, timeout_seconds: Optional[float] = None) -> bool:
        """
        Wait for a workflow to complete or be cancelled.
        
        Args:
            workflow_id: ID of the workflow to wait for
            timeout_seconds: Optional timeout in seconds
            
        Returns:
            True if workflow completed/cancelled, False if timeout occurred
        """
        if workflow_id not in self.active_executions:
            return True  # Already completed
        
        execution = self.active_executions[workflow_id]
        
        # Wait for all tasks to complete or be cancelled
        try:
            if timeout_seconds:
                await asyncio.wait_for(
                    self._wait_for_all_tasks(execution),
                    timeout=timeout_seconds
                )
            else:
                await self._wait_for_all_tasks(execution)
            return True
        except asyncio.TimeoutError:
            return False
    
    async def _wait_for_all_tasks(self, execution: WorkflowExecution) -> None:
        """Wait for all tasks in a workflow execution to complete."""
        while execution.tasks:
            # Wait for any task to complete
            if execution.tasks:
                done, pending = await asyncio.wait(
                    execution.tasks.values(),
                    return_when=asyncio.FIRST_COMPLETED
                )
                
                # Remove completed tasks
                completed_step_ids = []
                for step_id, task in execution.tasks.items():
                    if task in done:
                        completed_step_ids.append(step_id)
                
                for step_id in completed_step_ids:
                    del execution.tasks[step_id]
            
            # Small delay to prevent busy waiting
            await asyncio.sleep(0.001)
