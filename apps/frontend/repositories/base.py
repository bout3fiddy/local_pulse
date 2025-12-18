"""
Base repository utilities for database operations.

@summary: Provides a generic PartialUpdateBuilder for constructing dynamic
SQL UPDATE queries that only update explicitly provided fields.
"""

import logging
from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple, Dict

logger = logging.getLogger(__name__)


# Sentinel value to distinguish "not provided" from "explicitly None"
NOT_PROVIDED = object()


@dataclass
class UpdateField:
    """
    Represents a field to be updated in a SQL query.
    
    @type column: str
    @ivar column: Database column name
    
    @type value: Any
    @ivar value: Value to set (use NOT_PROVIDED to skip)
    
    @type cast_type: Optional[str]
    @ivar cast_type: SQL type cast (e.g., '::jsonb', '::text')
    """
    column: str
    value: Any
    cast_type: Optional[str] = None
    
    @property
    def is_provided(self) -> bool:
        """Check if this field was explicitly provided (not NOT_PROVIDED sentinel)."""
        return self.value is not NOT_PROVIDED


class PartialUpdateBuilder:
    """
    Builder for constructing dynamic SQL UPDATE queries.
    
    Supports partial updates where only explicitly provided fields are updated.
    Uses parameter indexing for safe SQL construction.
    
    @type table_name: str
    @ivar table_name: Name of the table to update
    
    @type fields: List[UpdateField]
    @ivar fields: Fields to potentially update
    
    @type where_conditions: List[Tuple[str, Any]]
    @ivar where_conditions: WHERE clause conditions as (column, value) tuples
    
    @example:
        >>> builder = PartialUpdateBuilder('events')
        >>> builder.add_field('title', 'New Title')
        >>> builder.add_field('description', NOT_PROVIDED)  # Will be skipped
        >>> builder.add_field('pricing', {'min': 10}, cast_type='::jsonb')
        >>> builder.add_where('poster_id', poster_id)
        >>> sql, params = builder.build()
        >>> # sql: "UPDATE events SET title = $1, pricing = $2::jsonb WHERE poster_id = $3"
        >>> # params: ['New Title', '{"min": 10}', poster_id]
    """
    
    def __init__(self, table_name: str):
        """
        Initialize the builder for a specific table.
        
        @type table_name: str
        @param table_name: Name of the database table
        """
        self.table_name = table_name
        self.fields: List[UpdateField] = []
        self.where_conditions: List[Tuple[str, Any]] = []
        self._always_update: List[Tuple[str, str]] = []  # (column, raw_sql_value)
    
    def add_field(
        self, 
        column: str, 
        value: Any, 
        cast_type: Optional[str] = None
    ) -> 'PartialUpdateBuilder':
        """
        Add a field to potentially update.
        
        The field will only be included in the UPDATE if value is not NOT_PROVIDED.
        
        @type column: str
        @param column: Database column name
        
        @type value: Any
        @param value: Value to set (use NOT_PROVIDED to skip this field)
        
        @type cast_type: Optional[str]
        @param cast_type: SQL type cast (e.g., '::jsonb')
        
        @rtype: PartialUpdateBuilder
        @return: Self for chaining
        """
        self.fields.append(UpdateField(column=column, value=value, cast_type=cast_type))
        return self
    
    def add_field_if_key_exists(
        self,
        column: str,
        data: Dict[str, Any],
        key: str,
        transform: Optional[callable] = None,
        cast_type: Optional[str] = None
    ) -> 'PartialUpdateBuilder':
        """
        Add a field only if a key exists in the provided dictionary.
        
        This is useful for partial updates where we only want to update
        fields that were explicitly sent in the request.
        
        @type column: str
        @param column: Database column name
        
        @type data: Dict[str, Any]
        @param data: Dictionary to check for key presence
        
        @type key: str
        @param key: Key to look for in the dictionary
        
        @type transform: Optional[callable]
        @param transform: Function to transform the value (e.g., json.dumps)
        
        @type cast_type: Optional[str]
        @param cast_type: SQL type cast (e.g., '::jsonb')
        
        @rtype: PartialUpdateBuilder
        @return: Self for chaining
        """
        if key in data:
            value = data[key]
            if transform:
                value = transform(value)
            self.fields.append(UpdateField(column=column, value=value, cast_type=cast_type))
        else:
            self.fields.append(UpdateField(column=column, value=NOT_PROVIDED, cast_type=cast_type))
        return self
    
    def add_always_update(self, column: str, raw_sql: str) -> 'PartialUpdateBuilder':
        """
        Add a field that is always updated with a raw SQL expression.
        
        Use this for fields like 'updated_at = NOW()' that don't need parameters.
        
        @type column: str
        @param column: Database column name
        
        @type raw_sql: str
        @param raw_sql: Raw SQL expression (e.g., 'NOW()')
        
        @rtype: PartialUpdateBuilder
        @return: Self for chaining
        """
        self._always_update.append((column, raw_sql))
        return self
    
    def add_where(self, column: str, value: Any) -> 'PartialUpdateBuilder':
        """
        Add a WHERE condition.
        
        @type column: str
        @param column: Column name for condition
        
        @type value: Any
        @param value: Value to match
        
        @rtype: PartialUpdateBuilder
        @return: Self for chaining
        """
        self.where_conditions.append((column, value))
        return self
    
    def build(self) -> Tuple[Optional[str], List[Any]]:
        """
        Build the SQL UPDATE query and parameter list.
        
        @rtype: Tuple[Optional[str], List[Any]]
        @return: Tuple of (sql_query, params) or (None, []) if no fields to update
        
        @example:
            >>> sql, params = builder.build()
            >>> if sql:
            ...     await conn.execute(sql, *params)
        """
        # Filter to only fields that were provided
        provided_fields = [f for f in self.fields if f.is_provided]
        
        if not provided_fields and not self._always_update:
            logger.debug(f"No fields to update for {self.table_name}")
            return None, []
        
        set_clauses = []
        params = []
        param_idx = 1
        
        # Add parameterized fields
        for field in provided_fields:
            cast = field.cast_type or ''
            set_clauses.append(f"{field.column} = ${param_idx}{cast}")
            params.append(field.value)
            param_idx += 1
        
        # Add always-update fields (raw SQL, no parameter)
        for column, raw_sql in self._always_update:
            set_clauses.append(f"{column} = {raw_sql}")
        
        # Build WHERE clause
        where_clauses = []
        for column, value in self.where_conditions:
            where_clauses.append(f"{column} = ${param_idx}")
            params.append(value)
            param_idx += 1
        
        # Construct final query
        sql = f"UPDATE {self.table_name} SET {', '.join(set_clauses)}"
        if where_clauses:
            sql += f" WHERE {' AND '.join(where_clauses)}"
        
        logger.debug(f"Built UPDATE query for {self.table_name}: {len(provided_fields)} fields, {len(self.where_conditions)} conditions")
        return sql, params
    
    def has_updates(self) -> bool:
        """
        Check if there are any fields to update.
        
        @rtype: bool
        @return: True if at least one field is provided for update
        """
        return any(f.is_provided for f in self.fields) or bool(self._always_update)
