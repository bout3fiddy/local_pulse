import { describe, expect, it } from 'vitest';
import { toCropCoverStyle } from './cropTransform';

describe('toCropCoverStyle', () => {
  it('returns a plain cover-fit style when no crop is present', () => {
    expect(toCropCoverStyle(null)).toEqual({
      width: '100%',
      height: '100%',
      'object-fit': 'cover',
    });
    expect(toCropCoverStyle(undefined)).toEqual({
      width: '100%',
      height: '100%',
      'object-fit': 'cover',
    });
  });

  it('scales and offsets the image so the crop region fills the container', () => {
    const style = toCropCoverStyle({
      x: 50,
      y: 100,
      width: 200,
      height: 200,
      naturalWidth: 400,
      naturalHeight: 400,
    });

    expect(style).toEqual({
      position: 'absolute',
      width: '200%',
      height: '200%',
      left: '-25%',
      top: '-50%',
    });
  });

  it('produces identity (100%, 0 offset) when the crop equals the natural image', () => {
    const style = toCropCoverStyle({
      x: 0,
      y: 0,
      width: 500,
      height: 500,
      naturalWidth: 500,
      naturalHeight: 500,
    });

    expect(style).toEqual({
      position: 'absolute',
      width: '100%',
      height: '100%',
      left: '0%',
      top: '0%',
    });
  });
});
