function R = fls_load_diagonal(R, loading)
%FLS_LOAD_DIAGONAL  Add loading * mean channel power to the diagonal. Without signal, add 1.
L = size(R, 1);
power = real(trace(R)) / L;
if power > 0
    R = R + loading * power * eye(L);
else
    R = R + eye(L);
end
end
