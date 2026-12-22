function img = bf_fft(comp, s, w, p)
%BF_FFT  Far-field beamformer: one spatial FFT per frequency. Defocused at short range.
%   comp  compressed element data, from fls_compress
%   w     (elements x 1) element weights that sum to 1
%   p.fft_wideband       false uses the center wavelength for the whole band (beam squint)
%   p.fft_padding        zero padding as a multiple of the number of elements
y = s.pos(:, 2);
M = numel(y);
d = (y(end) - y(1)) / (M - 1);
if any(abs(diff(y) - d) > 0.01 * d) || any(any(abs(s.pos(:, [1 3])) > 0.01 * d))
    error('fls:array', 'The FFT beamformer needs evenly spaced elements on a line.');
end
n = 2^nextpow2(p.fft_padding * M);
S = fft(comp.spec .* w, n, 1);                         % spatial frequency x frequency
f = comp.f_ref + comp.offsets;
if ~p.fft_wideband, f(:) = comp.f_ref; end
u = s.sin_bearing(:);
bin = (u * f) * d * n / s.c;                           % spatial frequency of every beam
low = floor(bin);
part = bin - low;
col = repmat(1:numel(f), numel(u), 1);
at = @(k) S(sub2ind(size(S), mod(k, n) + 1, col)) .* exp(1i * pi * (M - 1) / n * k);
beams = at(low) .* (1 - part) + at(low + 1) .* part;   % interpolate between FFT bins
beams = beams .* exp(-2i * pi * mean(y) / s.c * (u * f));
img = fls_sample_beams(beams, comp, s, s.range_m);
end
