# Recipe Execution Flow - Standardized Implementation Process

**Purpose**: A standardized workflow for implementing recipes in the de_onderbuik_v4 project. This document serves as a comprehensive prompt for AI coding assistants to ensure consistent, thorough implementation.

**Usage**: Reference this document when implementing any recipe, then attach the specific recipe document for detailed requirements.

## ⚠️ CRITICAL INSTRUCTIONS FOR AI AGENTS

**DO NOT WRITE ARCHITECTURE COMPLIANCE DOCS** - Only CHECK compliance with existing docs  
**ALWAYS RUN TESTS** - Execute `poetry run pytest` and `poetry run pytest --cov` commands  
**ALWAYS RUN STATIC ANALYSIS** - Execute ruff, vulture, and autoflake after implementation  
**MINIMAL DOCUMENTATION UPDATES** - Only update essential status information, do not create new docs  
**FOCUS ON IMPLEMENTATION** - Write code and tests, not extensive documentation

---

## Core Execution Principles

### 1. Navigation-First Approach

- **ALWAYS** check `@NAVIGATION_GUIDE.md` first to understand the codebase structure
- Use the navigation guide to locate relevant files, understand dependencies, and identify integration points
- Follow the file organization patterns and architectural principles outlined in the guide

### 2. Quality Standards Adherence

- **ALWAYS** check `@SYSTEM_PROMPT.md` for coding standards and architectural principles
- Follow the Pragmatic Resilience Architect philosophy
- Ensure all code follows the established patterns for error handling, logging, testing, and documentation

### 3. Test-Driven Implementation **[MUST RUN TESTS]**

- Write comprehensive tests for all new components
- Tests should cover happy path, edge cases and error conditions
- **CRITICAL**: Run `poetry run pytest` to execute tests after writing them
- Ensure all tests pass before considering implementation complete

---

## Step-by-Step Execution Flow

### Phase 1: Analysis and Planning

#### 1.1 Recipe Analysis

- [ ] Read the attached recipe document thoroughly
- [ ] Identify all components, interfaces, and dependencies required
- [ ] Map recipe requirements to existing codebase structure using NAVIGATION_GUIDE.md
- [ ] Identify any conflicts with existing implementations

#### 1.2 Architecture Alignment

- [ ] **READ and CHECK** recipe aligns with system architecture principles from SYSTEM_PROMPT.md (do not write new docs)
- [ ] **REVIEW** existing contracts in `core/contracts/` for relevant interfaces
- [ ] Identify integration points with existing components
- [ ] Plan for graceful degradation and error handling

#### 1.3 Test Strategy Planning

- [ ] Identify test categories needed (unit, integration, performance)
- [ ] Plan test data requirements and mock strategies
- [ ] Determine coverage targets and success criteria

### Phase 2: Implementation

#### 2.1 Contract Definition

- [ ] Create or update contracts in `core/contracts/` if needed
- [ ] Define clear interfaces following the "Expose Intent, Hide Mechanism" principle
- [ ] Ensure contracts are technology-agnostic and focused on behavior

#### 2.2 Core Implementation

- [ ] Implement core business logic following functional patterns
- [ ] Keep files under 300 lines with comprehensive documentation headers
- [ ] Include rich error handling with structured logging
- [ ] Add circuit breakers for external dependencies
- [ ] Implement caching strategies where appropriate

#### 2.3 Integration Implementation

- [ ] Connect new components to existing architecture
- [ ] Update API endpoints if required
- [ ] Ensure proper dependency injection
- [ ] Maintain stateless design principles

#### 2.4 Code Quality During Development **[CONTINUOUS CLEANUP]**

- [ ] **INCREMENTAL RUFF**: Run `poetry run ruff check de_onderbuik_v4/ --fix` periodically during development
- [ ] **IMPORT ORGANIZATION**: Ensure imports are properly organized and unused ones removed
- [ ] **TYPE ANNOTATIONS**: Use modern type annotations (dict, list, not Dict, List)
- [ ] **DEAD CODE CHECK**: Run `poetry run vulture de_onderbuik_v4/ --min-confidence 90` on new files

### Phase 3: Testing

#### 3.1 Unit Tests

- [ ] Write comprehensive unit tests for all new components
- [ ] Test happy paths, edge cases, and error conditions
- [ ] Mock external dependencies appropriately
- [ ] Achieve >90% code coverage

#### 3.2 Integration Tests

- [ ] Test component interactions and data flow
- [ ] Verify API endpoints work correctly
- [ ] Test database operations and data persistence
- [ ] Validate caching behavior

#### 3.3 Performance Tests

- [ ] Test performance boundaries defined in component documentation
- [ ] Verify latency requirements are met
- [ ] Test memory usage stays within limits
- [ ] Validate concurrent operation handling

#### 3.4 Test Execution **[CRITICAL - MUST RUN TESTS]**

- [ ] **RUN TESTS**: Execute `poetry run pytest` to run all tests
- [ ] **CHECK RESULTS**: Ensure all tests pass (fix failures immediately)
- [ ] **VERIFY COVERAGE**: Run `poetry run pytest --cov` to check coverage meets >90%
- [ ] **RE-RUN**: After fixing any issues, run tests again to confirm

### Phase 4: Documentation and Integration

#### 4.1 Code Documentation

- [ ] Ensure all files have comprehensive documentation headers
- [ ] Update existing documentation for modified components
- [ ] Add inline documentation for complex logic
- [ ] Update API documentation if endpoints changed

#### 4.2 Architecture Documentation Updates **[ONLY UPDATE IF ABSOLUTELY NECESSARY]**

- [ ] **CHECK FIRST**: Review if `NAVIGATION_GUIDE.md` already covers new components
- [ ] **MINIMAL UPDATES ONLY**: Add only essential new component locations if missing
- [ ] **NO NEW DOCS**: Do not create new architectural documentation
- [ ] **UPDATE STATUS ONLY**: Mark component completion status if tracking exists

#### 4.3 Progress Tracking Updates **[MINIMAL UPDATES ONLY]**

- [ ] **MARK RESOLVED**: Update `ISSUES_TO_RESOLVE.md` only to mark issues as resolved
- [ ] **LOG NEW ISSUES**: Add only critical new issues discovered during implementation
- [ ] **NO EXTENSIVE DOCS**: Do not write lengthy progress documentation

#### 4.4 Implementation Progress Updates **[STATUS UPDATES ONLY]**

- [ ] **MARK COMPLETE**: Update `IMPLEMENTATION_PROGRESS.md` completion status only
- [ ] **LIST COMPONENTS**: Add new components to completed sections (names only)
- [ ] **NO DETAILED DOCS**: Do not write extensive progress documentation

### Phase 5: Validation and Completion

#### 5.1 Recipe Compliance Verification

- [ ] Verify all recipe requirements have been implemented
- [ ] Check that implementation follows recipe specifications exactly
- [ ] Validate that all acceptance criteria are met
- [ ] Ensure no recipe requirements were missed or partially implemented

#### 5.2 System Integration Verification **[RUN TESTS AGAIN]**

- [ ] **RUN FULL TEST SUITE**: Execute `poetry run pytest` for all tests including existing ones
- [ ] **CHECK FOR REGRESSIONS**: Ensure no existing functionality is broken
- [ ] **VERIFY INTEGRATION**: Test new components work with existing system
- [ ] **PERFORMANCE CHECK**: Validate system performance is maintained

#### 5.3 Code Quality Verification **[MANDATORY STATIC ANALYSIS]**

- [ ] **RUN RUFF**: Execute `poetry run ruff check de_onderbuik_v4/ --fix` to clean up imports and style
- [ ] **RUN VULTURE**: Execute `poetry run vulture de_onderbuik_v4/ --min-confidence 80` to find unused code
- [ ] **RUN AUTOFLAKE**: Execute `poetry run autoflake --remove-all-unused-imports --recursive de_onderbuik_v4/` for import cleanup
- [ ] **VERIFY CLEANUP**: Ensure no unused imports, variables, or dead code remains
- [ ] **CHECK STATISTICS**: Run `poetry run ruff check de_onderbuik_v4/ --statistics` to verify improvement

#### 5.4 Final Documentation Pass **[REVIEW ONLY - NO NEW DOCS]**

- [ ] **REVIEW ONLY**: Check that existing documentation is still accurate
- [ ] **VERIFY ACCURACY**: Ensure code documentation reflects actual implementation
- [ ] **NO NEW DOCS**: Do not create new documentation unless absolutely critical
- [ ] **MINIMAL UPDATES**: Only update essential information if missing

---

## Quality Gates

### Before Implementation

- [ ] Recipe requirements are fully understood
- [ ] Architecture alignment is confirmed
- [ ] Test strategy is defined
- [ ] Integration points are identified

### During Implementation

- [ ] Code follows SYSTEM_PROMPT.md standards
- [ ] Files remain under 300 lines
- [ ] Error handling and logging are comprehensive
- [ ] Dependencies are properly isolated

### Before Completion **[CRITICAL GATES]**

- [ ] **TESTS PASS**: All tests pass with >90% coverage (run `poetry run pytest --cov`)
- [ ] **NO REGRESSIONS**: All existing functionality still works
- [ ] **RECIPE COMPLETE**: All recipe requirements are implemented
- [ ] **INTEGRATION WORKS**: New components integrate properly
- [ ] **CODE QUALITY**: Static analysis tools pass (ruff, vulture, autoflake)
- [ ] **NO DEAD CODE**: No unused imports, variables, or functions remain

### After Completion **[MINIMAL UPDATES ONLY]**

- [ ] **STATUS UPDATES**: Mark completion status in progress documents only
- [ ] **ESSENTIAL UPDATES**: Update navigation guide only if critical components added
- [ ] **ISSUE RESOLUTION**: Mark resolved issues in tracking documents
- [ ] **SYSTEM READY**: Verify system is stable for next recipe

---

## Common Patterns and Practices

### File Organization

- Keep related functionality together in logical modules
- Use clear, descriptive file names
- Follow existing directory structure patterns
- Separate interfaces from implementations

### Error Handling

- Use circuit breakers for external dependencies
- Implement graceful degradation strategies
- Log errors with structured context
- Provide meaningful error messages

### Testing Approach

- Test contracts, not implementations
- Use dependency injection for testability
- Mock external services and databases
- Write tests that serve as documentation

### Code Quality Maintenance

- **Ruff**: Primary linter for imports, style, and modernization
  - Run `poetry run ruff check de_onderbuik_v4/ --fix` after implementation
  - Fixes unused imports, modernizes type annotations, organizes imports
- **Vulture**: Dead code detection for unused classes, methods, functions
  - Run `poetry run vulture de_onderbuik_v4/ --min-confidence 80` to find unused code
  - Remove identified unused code with high confidence scores
- **Autoflake**: Automated import cleanup
  - Run `poetry run autoflake --remove-all-unused-imports --recursive de_onderbuik_v4/` for final cleanup
  - Ensures no unused imports remain after development

### Documentation Standards

- Start every file with comprehensive header
- Document design decisions and trade-offs
- Include usage examples
- Maintain navigation guides

---

## Success Criteria

A recipe implementation is considered complete when:

1. **Functionality**: All recipe requirements are implemented and working
2. **Quality**: Code follows architectural principles and quality standards
3. **Testing**: Comprehensive test coverage with all tests passing (verified by running `poetry run pytest --cov`)
4. **Code Cleanliness**: Static analysis tools pass with minimal issues (ruff, vulture, autoflake)
5. **Documentation**: Essential code documentation only - no extensive architecture docs
6. **Integration**: Seamless integration with existing system without regressions
7. **Compliance**: Full adherence to recipe specifications and acceptance criteria

---

## Usage Instructions

To use this execution flow:

1. **Read this document** to understand the complete process
2. **Attach the specific recipe** you want to implement
3. **Follow each phase** systematically, checking off items as you complete them
4. **Maintain focus** on quality, testing, and documentation throughout
5. **Validate completion** against all success criteria before finishing

Remember: The goal is not just to implement functionality, but to do so in a way that maintains system integrity, follows architectural principles, and sets up future success.

---

**Last Updated**: September 15, 2025
**Version**: 1.1 - Added mandatory static analysis tools (ruff, vulture, autoflake)
**Next Review**: After 3 recipe implementations to refine process

## 🧹 Static Analysis Integration

This execution flow now includes mandatory static analysis steps to maintain code quality:

- **Ruff**: Automatically fixes imports, style issues, and modernizes code
- **Vulture**: Detects and helps remove unused classes, methods, and functions
- **Autoflake**: Final cleanup of unused imports

These tools are integrated into the recipe execution process to ensure every implementation maintains high code quality standards and prevents accumulation of technical debt.
