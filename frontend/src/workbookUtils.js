// 练习册统一分类工具函数（确保首页、题库中心与答题切卷分类完全一致）

export const isXiao4Workbook = (w) => {
  const name = w?.name || '';
  return name.includes('肖4') || name.includes('终极预测4套卷') || name.includes('肖秀荣4');
};

export const isXiao8Workbook = (w) => {
  const name = w?.name || '';
  return !isXiao4Workbook(w) && (name.includes('肖8') || name.includes('冲刺8套卷') || name.includes('肖秀荣'));
};

export const is1000Workbook = (w) => {
  const name = w?.name || '';
  return !isXiao4Workbook(w) && !isXiao8Workbook(w) && (name.includes('1000题') || (w?.id >= 34 && w?.id <= 39));
};

export const isZhentiWorkbook = (w) => {
  const name = w?.name || '';
  return !isXiao4Workbook(w) && !isXiao8Workbook(w) && !is1000Workbook(w) && (name.includes('真题') || (w?.id >= 27 && w?.id <= 33));
};

export const isTaojuanWorkbook = (w) => {
  return !isXiao4Workbook(w) && !isXiao8Workbook(w) && !is1000Workbook(w) && !isZhentiWorkbook(w);
};
