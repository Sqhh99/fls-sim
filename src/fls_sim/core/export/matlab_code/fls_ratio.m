function q = fls_ratio(a, b)
%FLS_RATIO  a ./ b, and 0 where there is no signal.
q = zeros(size(a));
ok = b > 1e-30;
q(ok) = a(ok) ./ b(ok);
end
