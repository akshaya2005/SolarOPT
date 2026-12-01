import React, { useEffect, useRef } from 'react';
import Plotly from 'plotly.js-dist-min';
import _createPlotlyComponent from 'react-plotly.js/factory';

// Handle CJS/ESM interop differences across Vite development and production bundles
const createPlotlyComponent =
  typeof _createPlotlyComponent === 'function'
    ? _createPlotlyComponent
    : typeof _createPlotlyComponent?.default === 'function'
    ? _createPlotlyComponent.default
    : _createPlotlyComponent?.default?.default;

const PlotlyLib =
  Plotly && typeof Plotly.newPlot === 'function'
    ? Plotly
    : Plotly?.default && typeof Plotly.default.newPlot === 'function'
    ? Plotly.default
    : Plotly;

let PlotComponent = null;
try {
  if (typeof createPlotlyComponent === 'function' && PlotlyLib) {
    PlotComponent = createPlotlyComponent(PlotlyLib);
  }
} catch (e) {
  console.error('Failed to initialize Plotly component:', e);
}

export function Plot(props) {
  const wrapperRef = useRef(null);

  useEffect(() => {
    const container = wrapperRef.current;
    if (!container || typeof ResizeObserver === 'undefined' || !PlotlyLib?.Plots?.resize) {
      return undefined;
    }

    const observer = new ResizeObserver(() => {
      const plotEl = container.querySelector('.js-plotly-plot');
      if (plotEl) {
        PlotlyLib.Plots.resize(plotEl);
      }
    });

    observer.observe(container);
    return () => observer.disconnect();
  }, []);

  if (!PlotComponent) {
    return (
      <div style={{ padding: '20px', color: '#b91c1c', background: '#fef2f2', borderRadius: '8px' }}>
        Plot visualization is initializing or encountered an error.
      </div>
    );
  }

  return (
    <div ref={wrapperRef} style={{ width: '100%', height: '100%' }}>
      <PlotComponent {...props} />
    </div>
  );
}

export default Plot;

