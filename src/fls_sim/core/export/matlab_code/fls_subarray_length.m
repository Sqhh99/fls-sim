function L = fls_subarray_length(M, fraction)
%FLS_SUBARRAY_LENGTH  Channels per subarray.
L = min(max(floor(fraction * M + 0.5), 2), M);
end
