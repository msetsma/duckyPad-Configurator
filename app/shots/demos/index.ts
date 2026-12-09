import { appDemo } from './app';
import { studioDemo } from './a-studio';
import { actionDeckDemo } from './b-action-deck';
import { editorFirstDemo } from './c-editor-first';
import { mixedDemo } from './d-mixed';
import type { Demo } from './types';

export const DEMOS: Record<string, Demo> = {
  'app-today': appDemo,
  'a-studio': studioDemo,
  'b-action-deck': actionDeckDemo,
  'c-editor-first': editorFirstDemo,
  'd-mixed': mixedDemo,
};
