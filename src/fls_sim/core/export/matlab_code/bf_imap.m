function y = bf_imap(x, ~, p)
%BF_IMAP  Iterative maximum a posteriori beamformer.
%   Chernyakova et al., IEEE Trans. UFFC 66, 2019.
%   x  (ranges x elements) focused element samples of one beam, from fls_focus
%   p.imap_iterations    1 equals the Wiener filter
M = size(x, 2);
total = sum(x, 2);
y = total / M;
for k = 1:p.imap_iterations
    signal = abs(y).^2;
    noise = mean(abs(x - y).^2, 2);
    y = total .* fls_ratio(signal, noise + M * signal);
end
end
