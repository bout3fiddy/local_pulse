module.exports = {
  root: true,
  env: {
    browser: true,
    node: true,
    es2022: true,
  },
  parser: '@typescript-eslint/parser',
  parserOptions: {
    ecmaVersion: 2022,
    sourceType: 'module',
    ecmaFeatures: { jsx: true },
  },
  plugins: ['@typescript-eslint', 'solid', 'import'],
  extends: [
    'eslint:recommended',
    'plugin:@typescript-eslint/recommended',
    'plugin:solid/typescript',
    'plugin:import/recommended',
    'plugin:import/typescript',
    'prettier',
  ],
  settings: {
    'import/resolver': {
      typescript: {
        project: './tsconfig.json',
      },
    },
  },
  rules: {
    '@typescript-eslint/no-unused-vars': [
      'error',
      { argsIgnorePattern: '^_', varsIgnorePattern: '^_', caughtErrorsIgnorePattern: '^_' },
    ],
    '@typescript-eslint/no-explicit-any': 'error',
    'no-restricted-globals': [
      'error',
      {
        name: 'fetch',
        message: 'Use API helpers in src/lib/api (or src/lib/prefetch) instead of direct fetch.',
      },
    ],
    'no-restricted-imports': [
      'error',
      {
        patterns: [
          {
            group: ['@/components/ui/*'],
            message: 'Import UI primitives from "@/components/ui".',
          },
          {
            group: ['@/lib/api/client'],
            message: 'Use API modules in "@/lib/api" instead of the low-level client.',
          },
        ],
      },
    ],
  },
  overrides: [
    {
      files: ['src/lib/api/**/*.{ts,tsx}', 'src/lib/prefetch/**/*.{ts,tsx}'],
      rules: {
        'no-restricted-globals': 'off',
      },
    },
    {
      files: ['**/*.test.{ts,tsx}', '**/*.spec.{ts,tsx}'],
      rules: {
        '@typescript-eslint/no-unused-vars': 'off',
        'no-restricted-globals': 'off',
        'no-useless-escape': 'off',
        'solid/prefer-for': 'off',
        'solid/reactivity': 'off',
      },
    },
  ],
};
