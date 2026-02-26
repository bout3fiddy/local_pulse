module.exports = {
  rules: {
    'declaration-no-important': true,
    'at-rule-no-unknown': [
      true,
      {
        ignoreAtRules: ['tailwind', 'apply', 'layer', 'theme', 'responsive', 'variants', 'screen', 'utility'],
      },
    ],
    'function-no-unknown': [
      true,
      {
        ignoreFunctions: ['color-mix'],
      },
    ],
  },
  ignoreFiles: ['**/*.ts', '**/*.tsx', '**/*.js', '**/*.jsx'],
};
