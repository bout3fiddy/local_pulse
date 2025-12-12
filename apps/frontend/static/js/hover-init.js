/**
 * @file hover-init.js
 * @description Initialization script for hover animations on entity names and descriptions
 * 
 * Key Components:
 * - Applies TextAnimator to all elements with .hover-effect class
 * - Handles both individual elements and grouped hover targets
 * - Skips animation for long text (>100 characters) to avoid annoying effects on paragraphs
 * 
 * Navigation:
 * - Used in event_page.html.j2 for artist/venue cards
 * - Used in timeline.html.j2 for performer/venue names
 * 
 * Design Choices:
 * - Automatic initialization on page load
 * - Supports both standalone and grouped hover triggers
 * - Text length filtering: only short text (<= 100 chars) gets animated
 * - Non-blocking initialization with proper error handling
 */

import { TextAnimator } from './text-animator.js';

/**
 * Check if text is too long for animation (short paragraph or above)
 * @param {HTMLElement} element - Element to check
 * @returns {boolean} - True if text is short enough to animate
 */
const shouldAnimateText = (element) => {
  const text = element.textContent || '';
  const charCount = text.trim().length;
  // Skip animation for text longer than 100 characters (short paragraph threshold)
  return charCount <= 100;
};

/**
 * Initialize hover effects on all elements with hover-effect class
 */
const init = () => {
  try {
    // Find all hover groups (e.g., artist cards, performer cards)
    document.querySelectorAll('.hover-group').forEach(group => {
      const targets = Array.from(group.querySelectorAll('.hover-effect'))
        .filter(shouldAnimateText);
      const animators = targets.map(target => new TextAnimator(target));

      group.addEventListener('mouseenter', () => {
        animators.forEach(animator => animator.animate());
      });
    });

    // Find all standalone hover effects (links, standalone text)
    // Cooldown tracking for hero title (1 minute = 60000ms)
    const heroTitleCooldown = 60000; // 1 minute in milliseconds
    let heroTitleLastAnimated = 0;
    
    document.querySelectorAll('.hover-effect:not(.hover-group .hover-effect)').forEach(element => {
      if (!shouldAnimateText(element)) {
        return; // Skip long text elements
      }
      const animator = new TextAnimator(element);
      
      // Check if this is the hero title
      const isHeroTitle = element.classList.contains('hero-title');
      
      element.addEventListener('mouseenter', () => {
        // Apply cooldown only to hero title
        if (isHeroTitle) {
          const now = Date.now();
          const timeSinceLastAnimation = now - heroTitleLastAnimated;
          
          if (timeSinceLastAnimation < heroTitleCooldown) {
            // Still in cooldown, skip animation
            return;
          }
          
          // Update last animation time
          heroTitleLastAnimated = now;
        }
        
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

