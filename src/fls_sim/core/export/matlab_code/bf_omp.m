function s = bf_omp(b, G, p)
%BF_OMP  Orthogonal matching pursuit.
%   Pati, Rezaiifar and Krishnaprasad, Asilomar Conf. 1993.
%   b  (beams x rows) delay-and-sum beams, one column per range
%   G  (beams x beams) response of the array, from fls_response
%   p.omp_sources        echoes per row
s = complex(zeros(size(b)));
for n = 1:size(b, 2)
    left = b(:, n);
    set = zeros(1, 0);
    for k = 1:min(p.omp_sources, size(b, 1))
        c = abs(left).^2;
        c(set) = -1;
        [~, beam] = max(c);
        set(end + 1) = beam;                           %#ok<AGROW>
        a = (G(set, set) + 1e-6 * eye(k)) \ b(set, n);
        left = b(:, n) - G(:, set) * a;
    end
    s(set, n) = a;
end
end
