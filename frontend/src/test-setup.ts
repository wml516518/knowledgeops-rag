import '@testing-library/jest-dom/vitest';

beforeEach(() => {
  if (typeof window.localStorage.removeItem === 'function') {
    window.localStorage.removeItem('knowledgeops-language');
  }
  document.documentElement.lang = 'en';
});
