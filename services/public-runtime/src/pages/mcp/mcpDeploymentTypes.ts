export type McpDeploymentEnvironment = 'local' | 'production' | 'custom';

export type McpDeploymentInfo = {
  environment: McpDeploymentEnvironment;
  label: string;
  endpoint: string;
};
