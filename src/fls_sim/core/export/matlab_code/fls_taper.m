function w = fls_taper(kind, sll_db, M)
%FLS_TAPER  Element weights (M x 1) that sum to 1.
if M < 3, kind = 'none'; end
n = (0:M - 1).' - (M - 1) / 2;
x = 2 * pi * (1:M).' / (M + 1);                        % windows without their zero end points
switch kind
    case 'none'
        w = ones(M, 1);
    case 'hann'
        w = 0.5 - 0.5 * cos(x);
    case 'hamming'
        w = 0.54 - 0.46 * cos(x);
    case 'blackman'
        w = 0.42 - 0.5 * cos(x) + 0.08 * cos(2 * x);
    case 'chebyshev'
        % Samples of the Chebyshev polynomial of order M-1, then a DFT.
        k = 0:M - 1;
        v = cosh(acosh(10^(sll_db / 20)) / (M - 1)) * cos(pi * k / M);
        P = zeros(1, M);
        in = abs(v) <= 1;
        P(in) = cos((M - 1) * acos(v(in)));
        P(~in) = sign(v(~in)).^(M - 1) .* cosh((M - 1) * acosh(abs(v(~in))));
        w = cos(2 * pi * n * k / M) * P.';
    case 'taylor'
        A = acosh(10^(sll_db / 20)) / pi;
        nbar = max(4, ceil(2 * A^2 + 0.5));
        sigma2 = nbar^2 / (A^2 + (nbar - 0.5)^2);
        w = ones(M, 1);
        m = 1:nbar - 1;
        for i = m
            num = prod(1 - i^2 / sigma2 ./ (A^2 + (m - 0.5).^2));
            den = 2 * prod(1 - i^2 ./ m(m ~= i).^2);
            w = w + 2 * (-1)^(i + 1) * num / den * cos(2 * pi * i * n / M);
        end
    otherwise
        error('fls:window', 'Unknown window %s.', kind);
end
w = w / sum(w);
end
