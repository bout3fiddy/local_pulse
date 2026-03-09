export type McpDeploymentEnvironment = 'local' | 'staging' | 'production' | 'custom';

export type McpDeploymentInfo = {
  environment: McpDeploymentEnvironment;
  label: string;
  endpoint: string;
};
