/**
 * @file hover-init.js
 * @description Initialization script for hover animations on entity names and descriptions
 * 
 * Key Components:
 * - Applies TextAnimator to all elements with .hover-effect class
 * - Handles both individual elements and grouped hover targets
 * 
 * Navigation:
 * - Used in event_page.html.j2 for artist/venue cards
 * - Used in timeline.html.j2 for performer/venue names
 * 
 * Design Choices:
 * - Automatic initialization on page load
 * - Supports both standalone and grouped hover triggers
 * - Non-blocking initialization with proper error handling
 */

import { TextAnimator } from './text-animator.js';

/**
 * Initialize hover effects on all elements with hover-effect class
 */
const init = () => {
  try {
    // Find all hover groups (e.g., artist cards, performer cards)
    document.querySelectorAll('.hover-group').forEach(group => {
      const targets = Array.from(group.querySelectorAll('.hover-effect'));
      const animators = targets.map(target => new TextAnimator(target));

      group.addEventListener('mouseenter', () => {
        animators.forEach(animator => animator.animate());
      });
    });

    // Find all standalone hover effects (links, standalone text)
    document.querySelectorAll('.hover-effect:not(.hover-group .hover-effect)').forEach(element => {
      const animator = new TextAnimator(element);
      element.addEventListener('mouseenter', () => {
        animator.animate();
      });
    });

    console.log('✅ Hover animations initialized');
  } catch (error) {
    console.error('❌ Error initializing hover animations:', error);
  }
};

// Initialize on DOM content loaded
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', init);
} else {
  init();
}

