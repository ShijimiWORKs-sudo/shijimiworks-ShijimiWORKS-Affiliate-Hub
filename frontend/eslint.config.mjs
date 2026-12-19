import parser from '@typescript-eslint/parser';
import ts from '@typescript-eslint/eslint-plugin';

// Conservative correctness rules complement strict tsc. Style changes are
// deliberately not part of the release gate.
export default [{
  files: ['src/**/*.{ts,tsx}'],
  languageOptions: {parser, parserOptions: {ecmaVersion: 'latest', sourceType: 'module', ecmaFeatures: {jsx: true}}},
  plugins: {'@typescript-eslint': ts},
  rules: {
    'no-debugger': 'error',
    'no-dupe-else-if': 'error',
    'no-duplicate-case': 'error',
    'no-empty-pattern': 'error',
    'no-irregular-whitespace': 'error',
    'no-unreachable': 'error',
    '@typescript-eslint/no-explicit-any': 'error',
    '@typescript-eslint/no-unused-vars': ['error', {argsIgnorePattern: '^_', varsIgnorePattern: '^_'}],
  },
}];
