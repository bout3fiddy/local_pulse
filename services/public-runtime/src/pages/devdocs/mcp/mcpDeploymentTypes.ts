/**
 * MCP deployment environment types for the `/dev` page. Consumers:
 * `../DevDocs.tsx` (resolves + re-exports), `./McpDocSections.tsx`.
 */

export type McpDeploymentEnvironment = 'local' | 'production' | 'custom';

export type McpDeploymentInfo = {
  environment: McpDeploymentEnvironment;
  label: string;
  endpoint: string;
};
