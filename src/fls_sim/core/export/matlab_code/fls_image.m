function [img, quantity] = fls_image(method, comp, s, p)
%FLS_IMAGE  Image (ranges x beams) with one algorithm.
%   comp      result of fls_compress
%   s         sonar geometry, pulse and image grid (see run_beamforming.m)
%   p         parameters of all algorithms
%   quantity  'pressure' (peak, uPa), 'coherence' (0..1) or 'pseudospectrum'
r = s.range_m(:);  u = s.sin_bearing(:).';
M = size(s.pos, 1);
quantity = 'pressure';
flat = ones(M, 1) / M;
shading = fls_taper(s.array_shading, s.shading_sll_db, M);
bf = str2func(['bf_' method]);

switch method
    case {'fft', 'subband'}                            % work on the spectrum of every element
        img = bf(comp, s, shading, p);
        return
    case {'rl', 'clean', 'iaa', 'sbl', 'l1', 'omp'}    % work on whole range rows of the beam image
        w = flat;
        if any(strcmp(method, {'rl', 'clean'})), w = shading; end
        b = complex(zeros(numel(r), numel(u)));
        for j = 1:numel(u)
            b(:, j) = fls_focus(comp, s, r, u(j)) * w;
        end
        phase = pi * max(abs(s.pos(:, 2)))^2 / s.wavelength_m * (1 / max(r(1), 1e-3) - 1 / max(r(end), 1e-3));
        [zone, focus] = fls_zones(r, min(max(ceil(2 * phase), 1), 48));
        p.sin_bearing = u;
        p.sine_cell = s.sine_cell;
        img = complex(zeros(size(b)));
        for k = unique(zone).'
            in = zone == k;
            img(in, :) = bf(b(in, :).', fls_response(s, focus(k), w), p).';
        end
        return
    case {'das', 'cf', 'gcf', 'pcf', 'scf', 'wiener'}
        w = shading;
    case 'shaded'
        w = fls_taper(p.shaded_window, p.shaded_sll_db, M);
    case 'slsc'
        w = flat;  quantity = 'coherence';
    case 'music'
        w = flat;  quantity = 'pseudospectrum';
    otherwise
        w = flat;
end
step = s.sine_cell;
if numel(u) > 1, step = u(2) - u(1); end
p.cell_phase = 2 * pi * s.spacing_m * step / s.wavelength_m;   % phase per element between two beams
img = complex(zeros(numel(r), numel(u)));
for j = 1:numel(u)                                     % one beam at a time; parfor works here too
    img(:, j) = bf(fls_focus(comp, s, r, u(j)), w, p);
end
end
