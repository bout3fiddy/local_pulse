/**
 * @file text-animator.js
 * @description Character-level text hover animation with glitch effect
 * 
 * Key Components:
 * - TextAnimator class: Creates hover animations on text elements
 * - animate(): Triggers character-by-character scramble animation
 * - reset(): Restores text to original state
 * 
 * Navigation:
 * - Uses TextSplitter for character-level text manipulation
 * - Uses GSAP (global) for smooth animations
 * - Applied to entity names and descriptions via hover-effect class
 * 
 * Design Choices:
 * - Random character substitution for cyberpunk aesthetic
 * - Color variations matching Local Pulse terminal theme
 * - Staggered timing for wave effect across characters
 * - Automatic cleanup and reset on animation end
 * - GSAP (gsap) is loaded as a global variable from CDN
 */

// Import the TextSplitter class for handling text splitting.
import { TextSplitter } from './textSplitter.js';

// gsap is available as a global variable from GSAP CDN

// Character pool for random substitution effect
const lettersAndSymbols = ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i', 'j', 'k', 'l', 'm', 'n', 'o', 'p', 'q', 'r', 's', 't', 'u', 'v', 'w', 'x', 'y', 'z', '!', '@', '#', '$', '%', '^', '&', '*', '-', '_', '+', '=', ';', ':', '<', '>', ','];

// Color palette matching Local Pulse terminal theme
const randomColors = ['#59c2ff', '#95e6cb', '#ffcb6b', '#8bd49c']; // cyan, cyan-green, yellow, green

/**
 * Defines a class to create hover effects on text.
 * 
 * @class TextAnimator
 */
export class TextAnimator {
  /**
   * Constructor for TextAnimator
   * 
   * @param {HTMLElement} textElement - The text element to animate
   * @throws {Error} If invalid element provided
   */
  constructor(textElement) {
    // Check if the provided element is valid.
    if (!textElement || !(textElement instanceof HTMLElement)) {
      throw new Error('Invalid text element provided.');
    }

    this.textElement = textElement;
    this.originalChars = []; // Store the original characters
    this.splitText();
  }

  /**
   * Split text into characters for animation
   */
  splitText() {
    // Split text for animation and store the reference.
    this.splitter = new TextSplitter(this.textElement, {
      splitTypeTypes: 'words, chars'
    });

    // Save the initial state of each character
    this.originalChars = this.splitter.getChars().map(char => char.innerHTML);
    this.originalColors = this.splitter.getChars().map(char => getComputedStyle(char).color);
  }

  /**
   * Trigger the hover animation effect
   */
  animate() {
    // Reset any ongoing animations
    this.reset();

    // Query all individual characters in the line for animation.
    const chars = this.splitter.getChars();

    chars.forEach((char, position) => {
      let initialHTML = char.innerHTML;
      let initialColor = getComputedStyle(char).color;

      gsap
      .timeline()
      .fromTo(char, {
          opacity: 0,
          transformOrigin: '50% 0%'
      },
      {
        duration: 0.03,
        ease: 'none',
        onComplete: () => gsap.set(char, { innerHTML: initialHTML, color: initialColor, delay: 0.03 }),
        repeat: 3,
        repeatRefresh: true,
        repeatDelay: 0.1, // delay between repeats
        delay: (position + 1) * 0.08, // delay between chars
        innerHTML: () => {
          const randomChar = lettersAndSymbols[Math.floor(Math.random() * lettersAndSymbols.length)];
          const randomColor = randomColors[Math.floor(Math.random() * randomColors.length)];
          gsap.set(char, { color: randomColor });
          return randomChar;
        },
        opacity: 1
      })
    });
  }

  /**
   * Reset text to original state
   */
  reset() {
    // Reset the text to its original state
    const chars = this.splitter.getChars();
    chars.forEach((char, index) => {
      gsap.killTweensOf(char); // Ensure no ongoing animations
      char.innerHTML = this.originalChars[index];
      char.style.color = this.originalColors[index]; // Reset the color
    });
  }
}

