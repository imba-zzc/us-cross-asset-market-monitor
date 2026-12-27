// Only the explicit URL selects the case. This module contains no observations.
export const demoNotice = 'DEMO DATA · SYNTHETIC INPUTS ONLY · 虚构教学数据，非市场观测';
export const caseHome = '/?demo=case';
export const isLesson = (params: Pick<URLSearchParams, 'get'>) => params.get('demo') === 'case';
export const isDemo = (params: Pick<URLSearchParams, 'get'>) => isLesson(params) || params.get('demo') === '1';
