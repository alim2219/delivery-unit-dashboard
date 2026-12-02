// Formatters for Dash slider tooltips (referenced by name from the Python layout).
window.dccFunctions = window.dccFunctions || {};
window.dccFunctions.percent = function (value) {
  return (value * 100).toFixed(1) + "%";
};
window.dccFunctions.thousands = function (value) {
  return Math.round(value).toLocaleString("en-GB");
};
